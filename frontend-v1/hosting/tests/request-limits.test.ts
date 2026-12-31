import assert from "node:assert/strict";
import { once } from "node:events";
import { createServer, request as httpRequest, type ClientRequest, type IncomingMessage } from "node:http";
import { createRequire } from "node:module";
import type { AddressInfo } from "node:net";
import test, { after, before, mock } from "node:test";
import { encode } from "next-auth/jwt";
import { SESSION_COOKIE } from "../lib/auth-config.ts";
import { IDENTITY, SETTINGS } from "./fixtures.ts";

Object.assign(process.env, { K_SERVICE: "ocean-v1-beta-serving", DEPLOYMENT_ENV: "production", AUTH_MODE: "required", V1_PUBLIC_ORIGIN: "https://oceaninfobio.com", V1_AUTH_SECRET: SETTINGS.authSecret });
createRequire(import.meta.url)("../../../deploy/gcp/beta/serving-frontend/forwarded-adapter.cjs");

/** A session cookie as the sign-in library makes it. */
const session = (options: Partial<Parameters<typeof encode>[0]> = {}) => encode({ token: { sub: IDENTITY.subject, v1Identity: IDENTITY }, secret: SETTINGS.authSecret, salt: SESSION_COOKIE, maxAge: 3600, ...options });
const TOKEN = await session(), COOKIE = `other=1; ${SESSION_COOKIE}=${TOKEN}`, UNKNOWN = `${SESSION_COOKIE}=x`;
let reached = 0, port = 0;
// Reads the whole body first, as Next does, then answers with its size.
const server = createServer(async (req, res) => {
  reached++; let bytes = 0;
  try { for await (const chunk of req) bytes += (chunk as Buffer).length; } catch { return; }
  if (!res.headersSent) res.end(String(bytes));
});
before(async () => { server.listen(0, "127.0.0.1"); await once(server, "listening"); port = (server.address() as AddressInfo).port; });
after(() => { server.closeAllConnections(); server.close(); });

const open = (path: string, headers: Record<string, string | number> = {}, method = "POST") =>
  httpRequest({ host: "127.0.0.1", port, path, method, headers, agent: false }).on("error", () => undefined);
async function answer(req: ClientRequest) {
  const [res] = await once(req, "response") as [IncomingMessage];
  let text = ""; for await (const chunk of res) text += chunk;
  return { status: res.statusCode, headers: res.headers, text };
}
/** Sends the headers and part of the body, and never the rest. */
const unfinished = (path: string, headers: Record<string, string | number> = {}, method = "POST") => { const req = open(path, { "Content-Length": 1000, ...headers }, method); req.write("x"); return req; };

test("a request without a valid session is answered before its body arrives", async () => {
  reached = 0;
  const ended = `${SESSION_COOKIE}=${await session({ maxAge: -60 })}`;
  for (const cookie of ["", "other=1", "x__Host-ocean-v1-session=abc", "__Host-ocean-v1-session=", UNKNOWN, ended]) {
    const refused = await answer(unfinished("/my-data/upload", { "Content-Type": "application/json", Cookie: cookie }));
    assert.equal(refused.status, 401); assert.equal(refused.headers.connection, "close");
    assert.equal(JSON.parse(refused.text).error.code, "authentication_required");
  }
  assert.equal(reached, 0);
});

test("signing out after the session ended leads to the sign-in page", async () => {
  for (const Cookie of ["", `${SESSION_COOKIE}=${await session({ maxAge: -60 })}`]) {
    const form = await answer(unfinished("/", { Cookie, "Content-Type": "multipart/form-data; boundary=x" }));
    assert.equal(form.status, 303); assert.equal(form.headers.location, "/login");
    const action = await answer(unfinished("/", { Cookie, "Content-Type": "multipart/form-data; boundary=x", "Next-Action": "abc" }));
    assert.equal(action.status, 401); assert.equal(action.headers["x-action-redirect"], "/login;push");
  }
});

test("complete requests pass unchanged", async () => {
  const send = (req: ClientRequest, body = "") => { req.end(body); return answer(req); };
  assert.equal((await send(open("/", {}, "GET"))).text, "0");
  assert.equal((await send(open("/login?lang=ja"), "x".repeat(500))).text, "500");
  assert.equal((await send(open("/catalogue/list", { Cookie: COOKIE }), "x".repeat(900_000))).text, "900000");
  assert.equal((await send(open("/my-data/upload", { Cookie: COOKIE }), "x".repeat(13_985_109))).text, "13985109");
});

test("a body over the limit is refused, with or without a stated length", async () => {
  for (const [path, bytes] of [["/login", 65_537], ["/api/auth/signout", 65_537], ["/catalogue/list", 1_048_577], ["/my-data/upload", 14_680_065]] as const) {
    assert.equal((await answer(unfinished(path, { Cookie: COOKIE, "Content-Length": bytes }))).status, 413, path);
    const streamed = open(path, { Cookie: COOKIE, "Transfer-Encoding": "chunked" }); streamed.write("x".repeat(bytes));
    assert.equal((await answer(streamed)).status, 413, path);
  }
});

test("only sessions this site issued may send data", async () => {
  const send = async (cookie: string) => { const req = open("/my-data/upload", { Cookie: cookie }); req.end("x".repeat(100_000)); return (await answer(req)).status; };
  const long = await session({ token: { v1Identity: IDENTITY, filler: "y".repeat(40_000 / 4) } });
  const parts = Array.from({ length: Math.ceil(long.length / 1000) }, (_, i) => `${SESSION_COOKIE}.${i}=${long.slice(i * 1000, i * 1000 + 1000)}`);
  assert(parts.length > 10); // so that .10 must come after .9, whatever order the browser sends
  for (const cookie of [COOKIE, parts.join("; "), [...parts].reverse().join(";"), `${SESSION_COOKIE}=${await session({ maxAge: -5 })}`]) assert.equal(await send(cookie), 200);
  const cut = TOKEN.split("."), changed = (part: number) => cut.map((text, i) => i === part ? (text[0] === "A" ? "B" : "A") + text.slice(1) : text).join(".");
  const refused = { "made up": "x", "header changed": changed(0), "vector changed": changed(2), "content changed": changed(3), "seal changed": changed(4), "no seal": cut.slice(0, 4).join(".") + ".",
    "a part more": TOKEN + ".x", ended: await session({ maxAge: -60 }), "another secret": await session({ secret: "c".repeat(64) }), "another cookie's": await session({ salt: "__Host-ocean-v1-state" }) };
  for (const [name, token] of Object.entries(refused)) assert.equal(await send(`${SESSION_COOKIE}=${token}`), 401, name); // sign in first, whatever the size
  assert.equal(await send(parts.slice(1).join("; ")), 401);
  const streamed = open("/my-data/upload", { Cookie: UNKNOWN, "Transfer-Encoding": "chunked" }); streamed.write("x".repeat(65_537));
  const asked = await answer(streamed); assert.equal(asked.status, 401); assert.equal(JSON.parse(asked.text).error.code, "authentication_required");
});

test("with an old session pages still open and signing in still works", async () => {
  for (const [path, method, body] of [["/", "GET", ""], ["/login", "GET", ""], ["/login", "POST", "x".repeat(500)], ["/api/auth/signout", "POST", "x".repeat(500)]] as const) {
    const req = open(path, { Cookie: UNKNOWN }, method); req.end(body);
    const passed = await answer(req); assert.equal(passed.status, 200, path); assert.equal(passed.text, String(body.length), path);
  }
});

test("a sign-in that arrives in pieces over two seconds is accepted", async () => {
  const req = open("/login", { "Content-Length": 500 }), answered = answer(req);
  for (let i = 0; i < 5; i++) { req.write("x".repeat(100)); if (i < 4) await new Promise(resolve => setTimeout(resolve, 500)); }
  req.end();
  assert.equal((await answered).text, "500");
});

test("a body must arrive in time: 65 seconds for a file, 30 for the rest, 3 for sign-in or without a verified session", async () => {
  mock.timers.enable({ apis: ["setTimeout"] });
  try {
    for (const [path, milliseconds, cookie, method] of [["/login", 3_000, COOKIE, "POST"], ["/login", 3_000, "", "POST"], ["/catalogue/list", 30_000, COOKIE, "POST"], ["/my-data/upload", 65_000, COOKIE, "POST"], ["/", 3_000, UNKNOWN, "GET"], ["/", 3_000, "", "GET"]] as const) {
      reached = 0; let answered = false;
      const req = unfinished(path, { Cookie: cookie }, method), late = answer(req).finally(() => { answered = true; });
      while (!reached) await new Promise(resolve => setImmediate(resolve));
      mock.timers.tick(milliseconds - 1);
      for (let i = 0; i < 50; i++) await new Promise(resolve => setImmediate(resolve));
      assert.equal(answered, false, path);
      mock.timers.tick(1);
      assert.equal((await late).status, 408, path);
    }
  } finally { mock.timers.reset(); }
});
