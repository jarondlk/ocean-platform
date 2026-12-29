"use strict";

// Cloud Run adds RFC Forwarded after the trusted LB's header action. Keep the
// accepted Next/auth code unchanged; remove only that redundant transport field.
// Next reads a request's whole body before any route runs, so the limits on
// bodies are here too.
const http = require("node:http");
const context = process.env;
// Each service may serve only its own addresses: the live site never answers as dev, and dev never as live.
const ORIGINS = Object.freeze({
  "ocean-v1-beta-serving": ["https://oceaninfobio.com", "https://beta.oceaninfobio.com"],
  "ocean-v1-dev-serving": ["https://dev.oceaninfobio.com"],
});
if (!Object.prototype.hasOwnProperty.call(ORIGINS, context.K_SERVICE)
    || context.DEPLOYMENT_ENV !== "production" || context.AUTH_MODE !== "required"
    || !ORIGINS[context.K_SERVICE].includes(context.V1_PUBLIC_ORIGIN)) {
  throw new Error("Independent beta transport configuration rejected");
}

const publicHost = new URL(context.V1_PUBLIC_ORIGIN).host;
const expected = Object.freeze({
  host: publicHost,
  "x-forwarded-host": publicHost,
  "x-forwarded-proto": "https",
  "x-forwarded-port": "443",
});
const own = Object.prototype.hasOwnProperty;
const originalEmit = http.Server.prototype.emit;

function canonicalRequest(request) {
  if (!(request instanceof http.IncomingMessage) || !Array.isArray(request.rawHeaders)
      || request.rawHeaders.length > 512 || request.rawHeaders.length % 2 !== 0) return false;
  const headers = request.headers;
  if (Object.entries(expected).some(([name, value]) => headers[name] !== value)) return false;
  const counts = { host: 0, "x-forwarded-host": 0, "x-forwarded-proto": 0, "x-forwarded-port": 0 };
  let forwarded = 0;
  for (let index = 0; index < request.rawHeaders.length; index += 2) {
    const name = request.rawHeaders[index], value = request.rawHeaders[index + 1];
    if (typeof name !== "string" || typeof value !== "string") return false;
    const lower = name.toLowerCase();
    if (own.call(expected, lower)) {
      if (value !== expected[lower] || ++counts[lower] !== 1) return false;
    }
    if (lower === "forwarded") forwarded++;
  }
  return forwarded > 0 && Object.values(counts).every(count => count === 1);
}

const SESSION = /(?:^|;\s*)__Host-ocean-v1-session(?:\.\d+)?=[^;\s]/;
/** The most bytes a request may send, and the time it has to arrive. lib/proxy.ts keeps the exact limit of each route. */
function bodyLimits(path) {
  if (path === "/login" || path.startsWith("/api/auth/")) return { signIn: true, bytes: 64 * 1024, milliseconds: 10_000 };
  if (path === "/my-data/upload") return { bytes: 14 * 1024 * 1024, milliseconds: 65_000 };
  return { bytes: 1024 * 1024, milliseconds: 30_000 };
}

/** Answers without waiting for the rest of the body; the connection closes after the answer. */
function refuse(request, response, status, code, headers = {}) {
  if (response.headersSent) { request.destroy(); return; }
  response.writeHead(status, { "Content-Type": "application/json", "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff", Connection: "close", ...headers });
  response.end(JSON.stringify({ error: { code, message: "The request was not accepted" } }));
}

/** False when the request has been answered here and must not reach Next. */
function admitted(request, response) {
  const limits = bodyLimits(request.url.split("?")[0]);
  if (!["GET", "HEAD", "OPTIONS"].includes(request.method) && !limits.signIn && !SESSION.test(request.headers.cookie ?? "")) {
    // A form on a page, such as "Sign out" after the session ended, goes to the sign-in page instead.
    const form = /^(?:multipart\/form-data|application\/x-www-form-urlencoded)\b/i.test(request.headers["content-type"] ?? "");
    if (request.headers["next-action"]) refuse(request, response, 401, "authentication_required", { "x-action-redirect": "/login;push" });
    else if (form) refuse(request, response, 303, "authentication_required", { Location: "/login" });
    else refuse(request, response, 401, "authentication_required");
    return false;
  }
  if (Number(request.headers["content-length"] ?? 0) > limits.bytes) {
    refuse(request, response, 413, "request_too_large");
    return false;
  }
  // A body sent without its length is counted as it arrives.
  let received = 0;
  const push = request.push;
  request.push = function (chunk, ...rest) {
    received += chunk?.length ?? 0;
    if (received <= limits.bytes) return Reflect.apply(push, this, [chunk, ...rest]);
    refuse(request, response, 413, "request_too_large");
    return false;
  };
  const timer = setTimeout(() => { if (!request.complete) refuse(request, response, 408, "request_deadline"); }, limits.milliseconds);
  request.once("close", () => clearTimeout(timer));
  response.once("close", () => clearTimeout(timer));
  return true;
}

http.Server.prototype.emit = function (event, ...args) {
  if (event === "request" && !admitted(args[0], args[1])) return true;
  if (event === "request" && canonicalRequest(args[0])) {
    const request = args[0], raw = [];
    // Materialize Node's public lazy view while rawHeaders still has its original
    // parser length; otherwise a later headersDistinct getter uses stale counts.
    const distinct = request.headersDistinct;
    for (let index = 0; index < request.rawHeaders.length; index += 2) {
      if (request.rawHeaders[index].toLowerCase() !== "forwarded") {
        raw.push(request.rawHeaders[index], request.rawHeaders[index + 1]);
      }
    }
    delete request.headers.forwarded;
    delete distinct.forwarded;
    request.rawHeaders = raw;
  }
  return Reflect.apply(originalEmit, this, [event, ...args]);
};
