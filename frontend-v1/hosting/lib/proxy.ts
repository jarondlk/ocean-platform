import { hostIdentity, mintInternalToken, type HostIdentity } from "./identity.ts";
import { requestAllowed, type HostSettings } from "./settings.ts";

const MAX_BODY = 65536, MAX_RESPONSE = 8 * 1024 * 1024;
// A saved chat carries its messages, so its save body may be larger.
const MAX_CHAT_SAVE_BODY = 900_000, CHAT_SAVE_PATH = "/research/assistant/chats/save";
// A person's own file is sent as base64 in JSON: 10 MB of file is about 13.4 MB here, and comes back the same size.
const MAX_FILE_BODY = 13_985_109, FILE_DEADLINE = 60_000, FILE_UPLOAD_PATH = "/my-data/upload", FILE_DOWNLOAD_PATH = "/my-data/download";
// One batch of satellite temperatures waits for NOAA's server.
const SATELLITE_PATH = "/my-data/satellite", REPLACE_PATH = "/my-data/replace";
// These may read or check the person's files again, which takes seconds for large ones.
const SLOW_PATHS = new Set([FILE_UPLOAD_PATH, FILE_DOWNLOAD_PATH, SATELLITE_PATH, REPLACE_PATH, "/my-data/get", "/my-data/update", "/my-data/sites", "/my-data/site", "/my-data/taxon", "/my-data/casts", "/my-data/logger", "/my-data/stations", "/my-data/station", "/my-data/station-cast"]);
// Catalogue reads and the account's saved chats. The data assistant streams
// through its own route (research/assistant/chat); old research paths are no
// longer forwarded.
const ALLOWED_PATHS = new Set([
  "/v1/runtime", "/catalogue/snapshots", "/catalogue/overview", "/catalogue/list", "/catalogue/open",
  "/catalogue/coverage", "/catalogue/query", "/catalogue/relationships", "/catalogue/analysis/get-published",
  "/catalogue/sources", "/catalogue/sources/files", "/catalogue/summary",
  "/catalogue/edna/sites", "/catalogue/edna/site", "/catalogue/edna/taxa", "/catalogue/edna/taxon", "/catalogue/edna/releases",
  "/catalogue/ctd/stations", "/catalogue/ctd/station", "/catalogue/ctd/cast",
  "/research/assistant/chats/list", "/research/assistant/chats/get", CHAT_SAVE_PATH, "/research/assistant/chats/delete",
  "/admin/users/list", "/admin/users/update", "/admin/users/activity", "/admin/invitations/create", "/admin/invitations/revoke", "/admin/evaluation/latest",
  "/my-data/list", "/my-data/create", FILE_UPLOAD_PATH, "/my-data/get", "/my-data/update", FILE_DOWNLOAD_PATH, "/my-data/delete", "/my-data/sites", "/my-data/site", "/my-data/taxon", REPLACE_PATH, SATELLITE_PATH, "/my-data/casts", "/my-data/logger",
  "/my-data/stations", "/my-data/station", "/my-data/station-cast",
]);
export function proxyPath(path: string, method: string): boolean {
  return ALLOWED_PATHS.has(path) && (path === "/v1/runtime" ? method === "GET" : method === "POST");
}
function error(status: number, code: string) {
  return Response.json({ error: { code, message: "The independent v1 service is unavailable" } }, {
    status, headers: { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" },
  });
}
/** Who is asking, or the answer to send instead: 401 without a session, 503 when the account couldn't be checked. */
async function caller(session: () => Promise<unknown>): Promise<HostIdentity | Response> {
  try {
    const value = await session() as { v1Identity?: unknown; v1Unchecked?: unknown } | null;
    if (value?.v1Unchecked) return error(503, "account_check_unavailable");
    return hostIdentity(value?.v1Identity) ?? error(401, "authentication_required");
  } catch { return error(401, "authentication_required"); }
}
export class HostBodyTimeout extends Error {}
export async function boundedBytes(body: ReadableStream<Uint8Array> | null, maximum: number, milliseconds = 15000): Promise<Uint8Array> {
  if (!body) return new Uint8Array();
  const reader = body.getReader(), parts: Uint8Array[] = []; let total = 0;
  let timedOut = false;
  const deadline = setTimeout(() => { timedOut = true; void reader.cancel().catch(() => undefined); }, milliseconds);
  try {
    while (true) {
      const part = await reader.read(); if (timedOut) throw new HostBodyTimeout(); if (part.done) break;
      total += part.value.byteLength;
      if (total > maximum) { await reader.cancel(); throw new RangeError("Body limit"); }
      parts.push(part.value);
    }
  } finally { clearTimeout(deadline); reader.releaseLock(); }
  const result = new Uint8Array(total); let offset = 0;
  for (const part of parts) { result.set(part, offset); offset += part.byteLength; }
  return result;
}
export async function proxyRequest(request: Request, settings: HostSettings,
    session: () => Promise<unknown>, fetcher: typeof fetch = fetch): Promise<Response> {
  if (!requestAllowed(request, settings)) return error(403, "origin_denied");
  const url = new URL(request.url);
  if (url.search || !proxyPath(url.pathname, request.method)) return error(404, "route_unavailable");
  const identity = await caller(session);
  if (identity instanceof Response) return identity;
  let body: Uint8Array | undefined;
  if (request.method === "POST") {
    if (request.headers.get("content-type")?.split(";")[0].trim() !== "application/json") return error(415, "invalid_media_type");
    const length = request.headers.get("content-length"), limit = url.pathname === FILE_UPLOAD_PATH ? MAX_FILE_BODY : url.pathname === CHAT_SAVE_PATH ? MAX_CHAT_SAVE_BODY : MAX_BODY;
    if (length !== null && (!/^\d+$/.test(length) || Number(length) > limit)) return error(413, "request_too_large");
    try { body = await boundedBytes(request.body, limit, url.pathname === FILE_UPLOAD_PATH ? FILE_DEADLINE : undefined); }
    catch (failure) { return failure instanceof HostBodyTimeout ? error(408, "request_deadline") : error(413, "request_too_large"); }
  }
  const file = url.pathname === FILE_UPLOAD_PATH || url.pathname === FILE_DOWNLOAD_PATH;
  const maximum = url.pathname === FILE_DOWNLOAD_PATH ? MAX_FILE_BODY : MAX_RESPONSE;
  try {
    const upstream = await fetcher(settings.apiOrigin + url.pathname, {
      method: request.method, redirect: "error", cache: "no-store", signal: AbortSignal.timeout(SLOW_PATHS.has(url.pathname) ? FILE_DEADLINE : 15000),
      headers: { Accept: "application/json", ...(body ? { "Content-Type": "application/json" } : {}),
        Authorization: "Bearer " + await mintInternalToken(identity, settings) },
      ...(body ? { body: body as BodyInit } : {}),
    });
    if (upstream.status >= 300 && upstream.status < 400) { await upstream.body?.cancel(); return error(502, "upstream_redirect_denied"); }
    const length = upstream.headers.get("content-length");
    if (length !== null && (!/^\d+$/.test(length) || Number(length) > maximum)) { await upstream.body?.cancel(); return error(502, "upstream_too_large"); }
    let responseBody;
    try { responseBody = await boundedBytes(upstream.body, maximum); }
    catch { return error(502, "upstream_body_unavailable"); }
    const headers = new Headers({ "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" });
    for (const name of ["content-type", "content-disposition", "x-export-truncated"]) {
      const value = upstream.headers.get(name); if (value !== null) headers.set(name, value);
    }
    return new Response(responseBody as BodyInit, { status: upstream.status, headers });
  } catch { return error(503, "backend_unavailable"); }
}

/** The chat assistant streams newline-delimited JSON for up to two minutes; everything else stays buffered. */
export const ASSISTANT_PATH = "/research/assistant/chat";
const MAX_ASSISTANT_BODY = 400_000, MAX_ASSISTANT_RESPONSE = 2 * 1024 * 1024;
export async function proxyAssistant(request: Request, settings: HostSettings,
    session: () => Promise<unknown>, fetcher: typeof fetch = fetch): Promise<Response> {
  if (!requestAllowed(request, settings)) return error(403, "origin_denied");
  const url = new URL(request.url);
  if (url.search || url.pathname !== ASSISTANT_PATH || request.method !== "POST") return error(404, "route_unavailable");
  const identity = await caller(session);
  if (identity instanceof Response) return identity;
  if (request.headers.get("content-type")?.split(";")[0].trim() !== "application/json") return error(415, "invalid_media_type");
  let body: Uint8Array;
  try { body = await boundedBytes(request.body, MAX_ASSISTANT_BODY); }
  catch (failure) { return failure instanceof HostBodyTimeout ? error(408, "request_deadline") : error(413, "request_too_large"); }
  let upstream: Response;
  try {
    upstream = await fetcher(settings.apiOrigin + ASSISTANT_PATH, {
      method: "POST", redirect: "error", cache: "no-store", signal: AbortSignal.timeout(150_000),
      headers: { Accept: "application/x-ndjson, application/json", "Content-Type": "application/json",
        Authorization: "Bearer " + await mintInternalToken(identity, settings) },
      body: body as BodyInit,
    });
  } catch { return error(503, "backend_unavailable"); }
  if (upstream.status >= 300 && upstream.status < 400) { await upstream.body?.cancel(); return error(502, "upstream_redirect_denied"); }
  const type = upstream.headers.get("content-type") ?? "application/json";
  if (!upstream.ok || !type.startsWith("application/x-ndjson")) {
    let small; try { small = await boundedBytes(upstream.body, 65536); } catch { return error(502, "upstream_body_unavailable"); }
    return new Response(small as BodyInit, { status: upstream.status, headers: {
      "Content-Type": type, "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
      ...(upstream.headers.get("retry-after") ? { "Retry-After": upstream.headers.get("retry-after")! } : {}) } });
  }
  let total = 0;
  const limit = new TransformStream<Uint8Array, Uint8Array>({ transform(chunk, controller) {
    total += chunk.byteLength;
    if (total > MAX_ASSISTANT_RESPONSE) controller.error(new RangeError("Response limit")); else controller.enqueue(chunk);
  } });
  return new Response(upstream.body!.pipeThrough(limit), { status: 200, headers: {
    "Content-Type": "application/x-ndjson", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "X-Accel-Buffering": "no" } });
}
