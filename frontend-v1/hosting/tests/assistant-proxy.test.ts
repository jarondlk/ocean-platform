import assert from "node:assert/strict";
import test from "node:test";
import { jwtVerify } from "jose";
import { ASSISTANT_PATH, proxyAssistant } from "../lib/proxy.ts";
import { SETTINGS, IDENTITY, request } from "./fixtures.ts";

const session = async () => ({ v1Identity: IDENTITY });
const post = (path = ASSISTANT_PATH, body = '{"messages":[{"role":"user","text":"hi"}]}', headers: Record<string, string> = {}) =>
  request(path, { method: "POST", body, headers: { "Content-Type": "application/json", ...headers } });
const stream = (lines: string[]) => new ReadableStream<Uint8Array>({ start(c) { for (const l of lines) c.enqueue(new TextEncoder().encode(l + "\n")); c.close(); } });

test("assistant proxy streams ndjson with a fresh internal identity and no caller credentials", async () => {
  const response = await proxyAssistant(post(ASSISTANT_PATH, undefined, { Authorization: "Bearer attacker", Cookie: "x=y" }), SETTINGS, session, (async (url, init) => {
    assert.equal(url, "http://127.0.0.1:8000" + ASSISTANT_PATH);
    const headers = new Headers(init!.headers);
    assert.deepEqual([...headers.keys()].sort(), ["accept", "authorization", "content-type"]);
    const { payload } = await jwtVerify(headers.get("authorization")!.slice(7), new TextEncoder().encode(SETTINGS.internalSecret), { issuer: SETTINGS.issuer, audience: SETTINGS.audience });
    assert.equal(payload.sub, IDENTITY.subject);
    return new Response(stream(['{"type":"text","delta":"a"}', '{"type":"done"}']), { headers: { "Content-Type": "application/x-ndjson", "Set-Cookie": "s=1" } });
  }) as typeof fetch);
  assert.equal(response.status, 200); assert.equal(response.headers.get("set-cookie"), null);
  assert.equal(await response.text(), '{"type":"text","delta":"a"}\n{"type":"done"}\n');
});

test("assistant proxy passes limit errors through with Retry-After", async () => {
  const response = await proxyAssistant(post(), SETTINGS, session, (async () => new Response('{"error":{"code":"daily_limit"}}',
    { status: 429, headers: { "Content-Type": "application/json", "Retry-After": "3600" } })) as typeof fetch);
  assert.equal(response.status, 429); assert.equal(response.headers.get("retry-after"), "3600");
});

for (const [name, req] of [["other path", post("/research/runs/submit")], ["query", post(ASSISTANT_PATH + "?x=1")],
  ["GET", request(ASSISTANT_PATH, { method: "GET" })], ["text body", post(ASSISTANT_PATH, "hi", { "Content-Type": "text/plain" })]] as const) {
  test(`assistant proxy refuses ${name}`, async () => {
    let called = false;
    const response = await proxyAssistant(req, SETTINGS, session, (async () => { called = true; throw new Error(); }) as typeof fetch);
    assert.ok(response.status >= 400); assert.equal(called, false);
  });
}

test("assistant proxy requires a signed-in identity", async () => {
  const response = await proxyAssistant(post(), SETTINGS, async () => null, (async () => { throw new Error(); }) as typeof fetch);
  assert.equal(response.status, 401);
});
