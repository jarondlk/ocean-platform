import assert from "node:assert/strict";
import test from "node:test";
import { jwtVerify } from "jose";
import { ASSISTANT_PATH, boundedBytes, HostBodyTimeout, proxyAssistant, proxyPath, proxyRequest } from "../lib/proxy.ts";
import { SETTINGS, IDENTITY, request } from "./fixtures.ts";
const session = async () => ({ v1Identity: IDENTITY });
const post = (path: string, body = "{}", headers: Record<string, string> = {}) => request(path, { method: "POST", body, headers: { "Content-Type": "application/json", ...headers } });

test("actual proxy replaces caller auth/cookies and limits outgoing headers to the independent API", async () => {
  let count = 0;
  const response = await proxyRequest(post("/catalogue/list", "{}", {
    Authorization: "Bearer attacker", Cookie: "legacy-session=do-not-forward", "X-Forwarded-For": "attacker", "X-Owner-Id": "attacker",
  }), SETTINGS, session, (async (url, init) => {
    count++; assert.equal(url, "http://127.0.0.1:8000/catalogue/list");
    const headers = new Headers(init!.headers);
    assert.deepEqual([...headers.keys()].sort(), ["accept", "authorization", "content-type"]);
    assert.notEqual(headers.get("authorization"), "Bearer attacker");
    const { payload } = await jwtVerify(headers.get("authorization")!.slice(7), new TextEncoder().encode(SETTINGS.internalSecret), { issuer: SETTINGS.issuer, audience: SETTINGS.audience });
    assert.equal(payload.sub, IDENTITY.subject); assert.equal(payload.role, undefined);
    assert.equal(init!.redirect, "error"); assert.equal(init!.cache, "no-store");
    return new Response('{"version":"test-only-response"}', { status: 403, headers: {
      "Content-Type": "application/json", "Set-Cookie": "backend-secret=never-forward", Location: "https://evil.invalid",
      "X-Private-Diagnostic": "hidden", "Content-Disposition": "attachment; filename=test.json",
    } });
  }) as typeof fetch);
  assert.equal(count, 1); assert.equal(response.status, 403);
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.equal(response.headers.get("set-cookie"), null); assert.equal(response.headers.get("location"), null);
  assert.equal(response.headers.get("x-private-diagnostic"), null); assert.match(response.headers.get("content-disposition")!, /test.json/);
});

for (const path of ["/research/investigations/list", "/research/runs/submit", "/research/runs/status", "/research/answers/submit", "/research/evidence/open", "/research/experiments/approve", "/research/experiments/dispatch", "/internal/research/run", "/internal/research/answer", "/internal/research/dispatch", "/admin", "/me", "/chat", "/catalogue/list?target=legacy"]) {
  test(`host denies dispatch/admin/unconfigured proxy destination ${path}`, async () => {
    let called = false;
    const response = await proxyRequest(post(path), SETTINGS, session, (async () => { called = true; throw new Error(); }) as typeof fetch);
    assert.equal(response.status, 404); assert.equal(called, false);
  });
}
test("the account's saved chats are forwarded; only a chat save may carry a large body", async () => {
  for (const name of ["list", "get", "save", "delete"]) {
    assert(proxyPath(`/research/assistant/chats/${name}`, "POST")); assert.equal(proxyPath(`/research/assistant/chats/${name}`, "GET"), false);
  }
  assert.equal(proxyPath("/research/assistant/chats/export", "POST"), false);
  const seen: string[] = [];
  const fetcher = (async (url: string) => { seen.push(url); return new Response('{"saved":true}', { headers: { "Content-Type": "application/json" } }); }) as typeof fetch;
  const big = JSON.stringify({ text: "x".repeat(200_000) });
  assert.equal((await proxyRequest(post("/research/assistant/chats/save", big), SETTINGS, session, fetcher)).status, 200);
  assert.equal((await proxyRequest(post("/research/assistant/chats/list", big), SETTINGS, session, fetcher)).status, 413);
  assert.equal((await proxyRequest(post("/research/assistant/chats/save", "x".repeat(900_001)), SETTINGS, session, fetcher)).status, 413);
  assert.deepEqual(seen, ["http://127.0.0.1:8000/research/assistant/chats/save"]);
});
test("a person's own files may be large, going up and coming back; other requests about them may not", async () => {
  for (const name of ["list", "create", "upload", "get", "update", "download", "delete", "sites", "site", "taxon", "satellite", "replace", "casts", "stations", "station", "station-cast"]) { assert(proxyPath(`/my-data/${name}`, "POST")); assert.equal(proxyPath(`/my-data/${name}`, "GET"), false); }
  assert.equal(proxyPath("/my-data/export", "POST"), false);
  const large = "x".repeat(9 * 1024 * 1024); let calls = 0;
  const fetcher = (async () => { calls++; return new Response(large, { headers: { "Content-Type": "application/json" } }); }) as typeof fetch;
  assert.equal((await proxyRequest(post("/my-data/download"), SETTINGS, session, fetcher)).status, 200);
  assert.equal((await proxyRequest(post("/my-data/get"), SETTINGS, session, fetcher)).status, 502);
  assert.equal((await proxyRequest(post("/my-data/upload", large), SETTINGS, session, (async () => new Response("{}")) as typeof fetch)).status, 200);
  assert.equal((await proxyRequest(post("/my-data/update", large), SETTINGS, session, fetcher)).status, 413);
  assert.equal((await proxyRequest(post("/my-data/upload", "x".repeat(13_985_110)), SETTINGS, session, fetcher)).status, 413);
  assert.equal(calls, 2);
});
test("people administration is forwarded as POST only, and nothing else under /admin", () => {
  for (const path of ["/admin/users/list", "/admin/users/update", "/admin/users/activity", "/admin/invitations/create", "/admin/invitations/revoke", "/admin/evaluation/latest"]) {
    assert(proxyPath(path, "POST")); assert.equal(proxyPath(path, "GET"), false); assert.equal(proxyPath(path, "PATCH"), false);
  }
  for (const path of ["/admin/users", "/admin/invitations", "/admin/feedback/export", "/admin/users/delete", "/admin/evaluation", "/admin/evaluation/run"]) assert.equal(proxyPath(path, "POST"), false);
});
test("only runtime and catalogue reads are admitted", () => {
  for (const path of ["/catalogue/list", "/catalogue/open", "/catalogue/query"]) assert(proxyPath(path, "POST"));
  assert(proxyPath("/v1/runtime", "GET")); assert.equal(proxyPath("/v1/runtime", "POST"), false); assert.equal(proxyPath("/catalogue/list", "GET"), false);
});
test("authentication and exact-origin failures occur before any upstream call", async () => {
  let count = 0; const fetcher = (async () => { count++; return new Response("{}"); }) as typeof fetch;
  assert.equal((await proxyRequest(post("/catalogue/list"), SETTINGS, async () => null, fetcher)).status, 401);
  assert.equal((await proxyRequest(post("/catalogue/list"), SETTINGS, async () => { throw new Error(); }, fetcher)).status, 401);
  assert.equal((await proxyRequest(post("/catalogue/list", "{}", { Origin: "https://oceaninfobio.com" }), SETTINGS, session, fetcher)).status, 403);
  assert.equal(count, 0);
});
test("an account that can't be checked gets 503 and no upstream call", async () => {
  let count = 0; const fetcher = (async () => { count++; return new Response("{}"); }) as typeof fetch;
  const unchecked = async () => ({ v1Unchecked: true, v1Identity: IDENTITY });
  const response = await proxyRequest(post("/catalogue/list"), SETTINGS, unchecked, fetcher);
  assert.equal(response.status, 503); assert.equal((await response.json()).error.code, "account_check_unavailable");
  assert.equal((await proxyAssistant(post(ASSISTANT_PATH), SETTINGS, unchecked, fetcher)).status, 503);
  assert.equal(count, 0);
});
test("requests that check whole files may take 60 seconds, others 15", async t => {
  const limits: number[] = [];
  t.mock.method(AbortSignal, "timeout", (milliseconds: number) => { limits.push(milliseconds); return new AbortController().signal; });
  const limit = async (name: string) => {
    limits.length = 0; await proxyRequest(post("/my-data/" + name), SETTINGS, session, (async () => new Response("{}")) as typeof fetch);
    return limits[0];
  };
  for (const name of ["upload", "download", "replace", "satellite", "update", "get", "casts", "sites", "stations"]) assert.equal(await limit(name), 60_000, name);
  for (const name of ["list", "create", "delete", "site", "station"]) assert.equal(await limit(name), 15_000, name);
});
test("body/media/response bounds reject deceptive Content-Length and streaming overflow", async () => {
  let count = 0; const fetcher = (async () => { count++; return new Response("{}"); }) as typeof fetch;
  assert.equal((await proxyRequest(post("/catalogue/list", "{}", { "Content-Type": "text/plain" }), SETTINGS, session, fetcher)).status, 415);
  for (const value of ["-1", "not-a-size", "65537"]) assert.equal((await proxyRequest(post("/catalogue/list", "{}", { "Content-Length": value }), SETTINGS, session, fetcher)).status, 413);
  assert.equal((await proxyRequest(post("/catalogue/list", "x".repeat(65537)), SETTINGS, session, fetcher)).status, 413);
  assert.equal(count, 0);
  const tooLarge = await proxyRequest(post("/catalogue/list"), SETTINGS, session, (async () => new Response("{}", { headers: { "Content-Length": "8388609" } })) as typeof fetch);
  assert.equal(tooLarge.status, 502);
  const redirected = await proxyRequest(post("/catalogue/list"), SETTINGS, session, (async () => new Response(null, { status: 302, headers: { Location: "https://evil.invalid" } })) as typeof fetch);
  assert.equal(redirected.status, 502);
  const unavailable = await proxyRequest(post("/catalogue/list"), SETTINGS, session, (async () => { throw new Error("secret diagnostics"); }) as typeof fetch);
  assert.equal(unavailable.status, 503); assert.doesNotMatch(await unavailable.text(), /secret diagnostics/);
});
test("body reader cancels a stalled request and rejects streamed overflow within its deadline", async () => {
  let cancelled = false;
  const stalled = new ReadableStream<Uint8Array>({ cancel() { cancelled = true; } });
  await assert.rejects(boundedBytes(stalled, 100, 5), HostBodyTimeout); assert(cancelled);
  let overflowCancelled = false;
  const overflow = new ReadableStream<Uint8Array>({ start(c) { c.enqueue(new Uint8Array(101)); }, cancel() { overflowCancelled = true; } });
  await assert.rejects(boundedBytes(overflow, 100), RangeError); assert(overflowCancelled);
});
