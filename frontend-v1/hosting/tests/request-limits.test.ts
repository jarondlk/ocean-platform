import assert from "node:assert/strict";
import { once } from "node:events";
import { createServer, request as httpRequest, type ClientRequest, type IncomingMessage } from "node:http";
import { createRequire } from "node:module";
import type { AddressInfo } from "node:net";
import test, { after, before, mock } from "node:test";

Object.assign(process.env, { K_SERVICE: "ocean-v1-beta-serving", DEPLOYMENT_ENV: "production", AUTH_MODE: "required", V1_PUBLIC_ORIGIN: "https://oceaninfobio.com" });
createRequire(import.meta.url)("../../../deploy/gcp/beta/serving-frontend/forwarded-adapter.cjs");

const COOKIE = "other=1; __Host-ocean-v1-session.0=abc";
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
const unfinished = (path: string, headers: Record<string, string | number> = {}) => { const req = open(path, { "Content-Length": 1000, ...headers }); req.write("x"); return req; };

test("a request without a session cookie is answered before its body arrives", async () => {
  reached = 0;
  for (const cookie of ["", "other=1", "x__Host-ocean-v1-session=abc", "__Host-ocean-v1-session="]) {
    const refused = await answer(unfinished("/my-data/upload", { "Content-Type": "application/json", Cookie: cookie }));
    assert.equal(refused.status, 401); assert.equal(refused.headers.connection, "close");
    assert.equal(JSON.parse(refused.text).error.code, "authentication_required");
  }
  assert.equal(reached, 0);
});

test("signing out after the session ended leads to the sign-in page", async () => {
  const form = await answer(unfinished("/", { "Content-Type": "multipart/form-data; boundary=x" }));
  assert.equal(form.status, 303); assert.equal(form.headers.location, "/login");
  const action = await answer(unfinished("/", { "Content-Type": "multipart/form-data; boundary=x", "Next-Action": "abc" }));
  assert.equal(action.status, 401); assert.equal(action.headers["x-action-redirect"], "/login;push");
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

test("a body must arrive in time: 10 seconds for sign-in, 65 for a file, 30 for the rest", async () => {
  mock.timers.enable({ apis: ["setTimeout"] });
  try {
    for (const [path, milliseconds] of [["/login", 10_000], ["/catalogue/list", 30_000], ["/my-data/upload", 65_000]] as const) {
      reached = 0; let answered = false;
      const req = unfinished(path, { Cookie: COOKIE }), late = answer(req).finally(() => { answered = true; });
      while (!reached) await new Promise(resolve => setImmediate(resolve));
      mock.timers.tick(milliseconds - 1);
      for (let i = 0; i < 50; i++) await new Promise(resolve => setImmediate(resolve));
      assert.equal(answered, false, path);
      mock.timers.tick(1);
      assert.equal((await late).status, 408, path);
    }
  } finally { mock.timers.reset(); }
});
