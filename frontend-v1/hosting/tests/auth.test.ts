import assert from "node:assert/strict";
import test from "node:test";
import { Auth } from "@auth/core";
import { encode } from "next-auth/jwt";
import { authConfiguration, SESSION_COOKIE } from "../lib/auth-config.ts";
import type { AccountCheck } from "../lib/identity.ts";
import { SETTINGS, IDENTITY, request } from "./fixtures.ts";
import { noStore } from "../lib/no-store.ts";

test("actual auth provider discovery exposes only independent Google and a canonical callback", async () => {
  const response = await Auth(request("/api/auth/providers"), authConfiguration(SETTINGS, async () => "allowed"));
  const providers = await response.json();
  assert.deepEqual(Object.keys(providers), ["google"]);
  assert.equal(providers.google.callbackUrl, SETTINGS.origin + "/api/auth/callback/google");
});
test("actual CSRF endpoint sets only Secure HttpOnly host-only v1 cookies", async () => {
  const response = await Auth(request("/api/auth/csrf"), authConfiguration(SETTINGS, async () => "allowed"));
  assert.equal(response.status, 200); assert.equal(typeof (await response.json()).csrfToken, "string");
  const cookies = response.headers.getSetCookie(); assert(cookies.length > 0);
  for (const value of cookies) { assert.match(value, /^__Host-ocean-v1-/); assert.match(value, /; Path=\//i); assert.match(value, /; HttpOnly/i); assert.match(value, /; Secure/i); assert.match(value, /; SameSite=Lax/i); assert.doesNotMatch(value, /Domain=/i); }
});
test("actual encrypted session is revalidated against current API authority on every read", async () => {
  let check: AccountCheck = "allowed", calls = 0;
  const config = authConfiguration(SETTINGS, async identity => { calls++; assert.deepEqual(identity, IDENTITY); return check; });
  const value = await encode({ token: { sub: IDENTITY.subject, v1Identity: IDENTITY }, secret: SETTINGS.authSecret, salt: SESSION_COOKIE, maxAge: 3600 });
  const req = () => request("/api/auth/session", { headers: { Cookie: `${SESSION_COOKIE}=${value}` } });
  const accepted = await Auth(req(), config); assert.equal(accepted.status, 200);
  const session = await accepted.json(); assert.deepEqual(session.v1Identity, IDENTITY); assert.equal(session.role, undefined);
  assert.equal(calls, 1); check = "refused";
  const denied = await Auth(req(), config); const deniedSession = await denied.json();
  assert(!deniedSession?.v1Identity); assert.equal(calls, 2);
  assert(denied.headers.getSetCookie().some(cookie => cookie.startsWith(SESSION_COOKIE + "=") && /Max-Age=0/i.test(cookie)));
});
test("an account that can't be checked keeps its session, but the session names nobody until a check succeeds", async () => {
  let check: AccountCheck = "unknown";
  const config = authConfiguration(SETTINGS, async () => check);
  let cookie = `${SESSION_COOKIE}=${await encode({ token: { sub: IDENTITY.subject, v1Identity: IDENTITY }, secret: SETTINGS.authSecret, salt: SESSION_COOKIE, maxAge: 3600 })}`;
  const read = () => Auth(request("/api/auth/session", { headers: { Cookie: cookie } }), config);
  const unchecked = await read(), session = await unchecked.json();
  assert.deepEqual(Object.keys(session).sort(), ["expires", "v1Unchecked"]);
  const kept = unchecked.headers.getSetCookie().find(value => value.startsWith(SESSION_COOKIE + "="))!;
  assert.doesNotMatch(kept, /Max-Age=0/i);
  cookie = kept.split(";")[0]; check = "allowed";
  assert.deepEqual((await (await read()).json()).v1Identity, IDENTITY);
  cookie = kept.split(";")[0]; check = "refused";
  assert.equal(await (await read()).json(), null);
});
test("sign-in tells an account that can't be checked from one that is refused", async () => {
  let check: AccountCheck = "allowed";
  const { signIn, redirect } = authConfiguration(SETTINGS, async () => check).callbacks!;
  const attempt = (profile: object) => signIn!({ user: {}, account: { provider: "google", type: "oidc", providerAccountId: "x" }, profile } as Parameters<NonNullable<typeof signIn>>[0]);
  const profile = { sub: IDENTITY.subject, email: IDENTITY.email, email_verified: true, name: IDENTITY.name };
  assert.equal(await attempt(profile), true);
  check = "refused"; assert.equal(await attempt(profile), false);
  check = "unknown"; assert.equal(await attempt({ ...profile, email_verified: false }), false);
  const url = await attempt(profile); assert.equal(url, "/login?error=Unavailable");
  assert.equal(await redirect!({ url: String(url), baseUrl: SETTINGS.origin }), SETTINGS.origin + "/login?error=Unavailable");
  assert.equal(await redirect!({ url: "/login?error=Other", baseUrl: SETTINGS.origin }), SETTINGS.origin + "/");
});
test("legacy cookie names and wrong independent signing secret cannot authenticate", async () => {
  const config = authConfiguration(SETTINGS, async () => { throw new Error("Should not reach current account"); });
  const good = await encode({ token: { v1Identity: IDENTITY }, secret: SETTINGS.authSecret, salt: SESSION_COOKIE });
  const wrong = await encode({ token: { v1Identity: IDENTITY }, secret: "c".repeat(64), salt: SESSION_COOKIE });
  for (const cookie of [`authjs.session-token=${good}`, `next-auth.session-token=${good}`, `${SESSION_COOKIE}=${wrong}`]) {
    const response = await Auth(request("/api/auth/session", { headers: { Cookie: cookie } }), config);
    assert(!(await response.json())?.v1Identity);
  }
});
test("actual logout requires CSRF and clears the independent session", async () => {
  const config = authConfiguration(SETTINGS, async () => "allowed");
  const csrfResponse = await Auth(request("/api/auth/csrf"), config), csrf = (await csrfResponse.json()).csrfToken;
  const csrfCookies = csrfResponse.headers.getSetCookie().map(c => c.split(";")[0]).join("; ");
  const value = await encode({ token: { sub: IDENTITY.subject, v1Identity: IDENTITY }, secret: SETTINGS.authSecret, salt: SESSION_COOKIE });
  const response = await Auth(request("/api/auth/signout", { method: "POST", headers: {
    Cookie: `${csrfCookies}; ${SESSION_COOKIE}=${value}`, "Content-Type": "application/x-www-form-urlencoded",
  }, body: new URLSearchParams({ csrfToken: csrf, callbackUrl: "https://evil.invalid" }) }), config);
  assert(response.headers.getSetCookie().some(cookie => cookie.startsWith(SESSION_COOKIE + "=") && /Max-Age=0/i.test(cookie)));
  assert.equal(response.headers.get("location"), SETTINGS.origin + "/");
  const noCsrf = await Auth(request("/api/auth/signout", { method: "POST", headers: { Cookie: `${SESSION_COOKIE}=${value}`, "Content-Type": "application/x-www-form-urlencoded" }, body: "callbackUrl=/" }), config);
  assert(!noCsrf.headers.getSetCookie().some(cookie => cookie.startsWith(SESSION_COOKIE + "=") && /Max-Age=0/i.test(cookie)));
});
test("a repeated or stale sign-in callback returns to login, not an error status", async () => {
  // The browser's second callback arrives after the first used up the state and PKCE cookies.
  const response = noStore(await Auth(request("/api/auth/callback/google?code=used&state=used"), authConfiguration(SETTINGS, async () => "allowed")));
  assert.equal(response.status, 302);
  assert.equal(new URL(response.headers.get("Location")!).pathname, "/login");
  assert.match(response.headers.get("Location")!, /[?&]error=/);
  assert.equal(response.headers.get("Cache-Control"), "no-store");
});
test("no-store keeps status, location and every cookie of an immutable redirect", async () => {
  const original = Response.redirect(SETTINGS.origin + "/login?error=Configuration", 302);
  assert.throws(() => original.headers.set("Cache-Control", "no-store"));
  const source = new Response(null, { status: 302, headers: [["Location", "/x"], ["Set-Cookie", "a=1; Path=/"], ["Set-Cookie", "b=2; Path=/"]] });
  const copied = noStore(source);
  assert.equal(copied.status, 302); assert.equal(copied.headers.get("Location"), "/x");
  assert.deepEqual(copied.headers.getSetCookie(), ["a=1; Path=/", "b=2; Path=/"]);
  assert.equal(noStore(original).headers.get("Location"), SETTINGS.origin + "/login?error=Configuration");
});
