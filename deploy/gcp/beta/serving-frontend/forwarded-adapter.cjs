"use strict";

// Cloud Run adds RFC Forwarded after the trusted LB's header action. Keep the
// accepted Next/auth code unchanged; remove only that redundant transport field.
// Next reads a request's whole body before any route runs, so the limits on
// bodies are here too.
const crypto = require("node:crypto");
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

const SESSION = "__Host-ocean-v1-session", CHUNK = /^__Host-ocean-v1-session(?:\.(\d+))?$/;
// The key Auth.js derives for this cookie. The built host holds no copy of the library to load here; the tests compare the two.
const sessionKey = context.V1_AUTH_SECRET
  ? Buffer.from(crypto.hkdfSync("sha256", context.V1_AUTH_SECRET, SESSION, `Auth.js Generated Encryption Key (${SESSION})`, 64)) : null;

/** The session cookie's value; Auth.js splits a long one into numbered parts. */
function sessionToken(cookies = "") {
  return cookies.split(";").map(pair => {
    const at = pair.indexOf("="), name = CHUNK.exec(pair.slice(0, Math.max(at, 0)).trim());
    return name && { part: Number(name[1] ?? 0), value: pair.slice(at + 1).trim() };
  }).filter(chunk => chunk?.value).sort((a, b) => a.part - b.part).map(chunk => chunk.value).join("");
}
/** True for an unexpired session this host issued. Without one only reading and signing in go on to Next, which still decides who is signed in. */
function verified(token) {
  try {
    const [header, wrapped, iv, data, tag, ...rest] = token.split(".");
    const { alg, enc } = JSON.parse(Buffer.from(header, "base64url"));
    if (!sessionKey || alg !== "dir" || enc !== "A256CBC-HS512" || wrapped !== "" || rest.length) return false;
    const vector = Buffer.from(iv, "base64url"), sealed = Buffer.from(data, "base64url"), bits = Buffer.alloc(8);
    bits.writeBigUInt64BE(BigInt(header.length * 8));
    const expectedTag = crypto.createHmac("sha512", sessionKey.subarray(0, 32)).update(header).update(vector).update(sealed).update(bits).digest().subarray(0, 32);
    const given = Buffer.from(tag, "base64url");
    if (given.length !== 32 || !crypto.timingSafeEqual(given, expectedTag)) return false;
    const cipher = crypto.createDecipheriv("aes-256-cbc", sessionKey.subarray(32), vector);
    const { exp } = JSON.parse(Buffer.concat([cipher.update(sealed), cipher.final()]));
    return typeof exp === "number" && exp > Date.now() / 1000 - 15; // the clock difference Auth.js allows
  } catch { return false; }
}
/** The most bytes a request may send, and the time it has to arrive. lib/proxy.ts keeps the exact limit of each route. */
function bodyLimits(path, token) {
  // Signing in sends under 1 kB; 3 s leaves room for a slow line that has to send it again.
  const signIn = path === "/login" || path.startsWith("/api/auth/");
  if (signIn) return { signIn, bytes: 64 * 1024, milliseconds: 3_000 };
  if (!verified(token)) return { unverified: true, bytes: 64 * 1024, milliseconds: 3_000 };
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
  const token = sessionToken(request.headers.cookie), limits = bodyLimits(request.url.split("?")[0], token);
  if (!["GET", "HEAD", "OPTIONS"].includes(request.method) && limits.unverified) {
    // A form on a page, such as "Sign out" after the session ended, goes to the sign-in page instead.
    const form = /^(?:multipart\/form-data|application\/x-www-form-urlencoded)\b/i.test(request.headers["content-type"] ?? "");
    if (request.headers["next-action"]) refuse(request, response, 401, "authentication_required", { "x-action-redirect": "/login;push" });
    else if (form) refuse(request, response, 303, "authentication_required", { Location: "/login" });
    else refuse(request, response, 401, "authentication_required");
    return false;
  }
  // Without a verified session the way on is to sign in, not to send less.
  const tooLarge = () => limits.unverified ? refuse(request, response, 401, "authentication_required") : refuse(request, response, 413, "request_too_large");
  if (Number(request.headers["content-length"] ?? 0) > limits.bytes) {
    tooLarge();
    return false;
  }
  // A body sent without its length is counted as it arrives.
  let received = 0;
  const push = request.push;
  request.push = function (chunk, ...rest) {
    received += chunk?.length ?? 0;
    if (received <= limits.bytes) return Reflect.apply(push, this, [chunk, ...rest]);
    tooLarge();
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
