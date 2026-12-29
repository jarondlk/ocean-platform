import assert from "node:assert/strict";
import test from "node:test";
import { createServer, request as httpRequest } from "node:http";
import { createServer as tcpServer } from "node:net";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { encode } from "next-auth/jwt";
import { jwtVerify } from "jose";
import { ACCOUNT, ENV, IDENTITY, SETTINGS } from "../tests/fixtures.ts";
import { SESSION_COOKIE } from "../lib/auth-config.ts";

test("built Next host performs guarded login, encrypted session, private proxy, revocation and logout over actual HTTP", { timeout: 90000 }, async () => {
  let account: "active" | "suspended" | "unchecked" = "active", meCalls = 0, runtimeCalls = 0, submissionCalls = 0;
  const backend = createServer(async (req, res) => {
    try {
      assert.equal(req.headers.host, "127.0.0.1:8000");
      assert.equal(req.headers.cookie, undefined);
      const { payload } = await jwtVerify(String(req.headers.authorization).slice(7), new TextEncoder().encode(SETTINGS.internalSecret), {
        algorithms: ["HS256"], issuer: SETTINGS.issuer, audience: SETTINGS.audience, maxTokenAge: 60,
      });
      assert.equal(payload.sub, IDENTITY.subject); assert.equal(payload.role, undefined);
      res.setHeader("Content-Type", "application/json");
      if (req.url === "/me") { meCalls++; res.statusCode = { active: 200, suspended: 403, unchecked: 503 }[account]; res.end(JSON.stringify(account === "active" ? ACCOUNT : { detail: "Fixture" })); }
      else if (req.url === "/v1/runtime") { runtimeCalls++; res.end(JSON.stringify({ fixture: "actual-private-http-boundary-only" })); }
      else if (req.url === "/catalogue/list") {
        submissionCalls++;
        res.statusCode = 403;
        res.end(JSON.stringify({ error: { code: "readonly_stage" } }));
      }
      else if (req.url === "/my-data/upload") {
        let bytes = 0; for await (const chunk of req) bytes += (chunk as Buffer).length;
        res.end(JSON.stringify({ bytes }));
      }
      else { res.statusCode = 404; res.end("{}"); }
    } catch { res.statusCode = 401; res.end("{}"); }
  });
  // Fixed contract port: fail on an existing listener rather than contacting or replacing it.
  await new Promise<void>((resolve, reject) => { backend.once("error", reject); backend.listen(8000, "127.0.0.1", resolve); });
  const portProbe = tcpServer(); await new Promise<void>(resolve => portProbe.listen(0, "127.0.0.1", resolve));
  const address = portProbe.address(); assert(address && typeof address === "object"); const port = address.port;
  await new Promise<void>(resolve => portProbe.close(() => resolve()));
  let diagnostics = "";
  const child = spawn(process.execPath, [new URL("../.next/standalone/hosting/server.js", import.meta.url).pathname], {
    cwd: new URL("..", import.meta.url), env: { ...process.env, ...ENV, NEXT_TELEMETRY_DISABLED: "1",
      HOSTNAME: "127.0.0.1", PORT: String(port),
      // The live service starts with the same adapter.
      K_SERVICE: "ocean-v1-beta-serving",
      NODE_OPTIONS: `--require ${new URL("./provider-fixture.cjs", import.meta.url).pathname} --require ${new URL("../../../deploy/gcp/beta/serving-frontend/forwarded-adapter.cjs", import.meta.url).pathname}` }, stdio: ["ignore", "pipe", "pipe"],
  });
  const ready = new Promise<void>((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error("Owned Next host did not become ready")), 20000);
    const observe = (chunk: Buffer) => { diagnostics += chunk.toString(); if (diagnostics.includes("Ready in")) { clearTimeout(timer); resolve(); } };
    child.stdout.on("data", observe); child.stderr.on("data", observe);
    child.once("exit", code => { clearTimeout(timer); reject(new Error("Owned Next host exited before readiness: " + code)); });
  });
  const local = `http://127.0.0.1:${port}`;
  const actionBody = (name: string) => {
    const boundary = "ocean-fixture-" + crypto.randomUUID();
    return { contentType: "multipart/form-data; boundary=" + boundary,
      body: `--${boundary}\r\nContent-Disposition: form-data; name="${name}"\r\n\r\n\r\n--${boundary}--\r\n` };
  };
  const call = (path: string, init: RequestInit = {}) => {
    const headers = new Headers(init.headers); if (!headers.has("host")) headers.set("host", "beta.oceaninfobio.com");
    headers.set("x-forwarded-proto", "https");
    headers.set("x-forwarded-port", "443");
    // A transport-level test of trusted ingress must preserve Host exactly;
    // browser fetch/Undici rewrites Host to the loopback URL authority.
    return new Promise<Response>((resolve, reject) => {
      const outgoing = httpRequest(local + path, { method: init.method ?? "GET", headers: Object.fromEntries(headers) }, incoming => {
        const chunks: Buffer[] = [];
        incoming.on("data", chunk => chunks.push(Buffer.from(chunk)));
        incoming.on("error", reject);
        incoming.on("end", () => {
          const responseHeaders = new Headers();
          for (let i = 0; i < incoming.rawHeaders.length; i += 2) responseHeaders.append(incoming.rawHeaders[i], incoming.rawHeaders[i + 1]);
          resolve(new Response(Buffer.concat(chunks), { status: incoming.statusCode, headers: responseHeaders }));
        });
      });
      outgoing.on("error", reject); outgoing.setTimeout(15000, () => outgoing.destroy(new Error("Owned HTTP test deadline")));
      if (init.body) outgoing.write(String(init.body)); outgoing.end();
    });
  };
  /** Sends part of a body and never the rest; answers with the status and how long it took. */
  const unfinished = (path: string, headers: Record<string, string>) => new Promise<{ status?: number; seconds: number }>((resolve, reject) => {
    const started = Date.now();
    const outgoing = httpRequest(local + path, { method: "POST", agent: false, headers: { Host: "beta.oceaninfobio.com", Origin: SETTINGS.origin, "Content-Length": "1000", ...headers } },
      incoming => { incoming.resume(); resolve({ status: incoming.statusCode, seconds: (Date.now() - started) / 1000 }); });
    outgoing.on("error", reject); outgoing.write("x");
  });
  try {
    await ready;
    const deniedHost = await call("/login", { headers: { host: "evil.invalid" } }); assert.equal(deniedHost.status, 403);
    const login = await call("/login"); assert.equal(login.status, 200);
    assert.equal(login.headers.get("strict-transport-security"), "max-age=86400");
    assert.match(login.headers.get("content-security-policy")!, /form-action 'self' https:\/\/accounts.google.com/);
    const loginHtml = await login.text(); assert.match(loginHtml, /Sign in with Google/);
    const stylesheetPaths = Array.from(loginHtml.matchAll(/href="([^\"]+\.css)"/g), match => match[1]);
    assert(stylesheetPaths.length > 0);
    const stylesheets = await Promise.all(stylesheetPaths.map(async path => {
      const style = await call(path);
      assert.equal(style.status, 200);
      assert.match(style.headers.get("content-type")!, /text\/css/);
      return style.text();
    }));
    const css = stylesheets.join("\n");
    for (const family of ["IBM Plex Sans Variable", "IBM Plex Sans JP", "IBM Plex Mono"]) {
      const declaration = css.split("}").find(rule => rule.includes("@font-face") && rule.includes(family));
      const fontPath = declaration?.match(/url\(["']?(\/_next\/static\/media\/[^)"']+\.woff2)/)?.[1];
      assert(fontPath, `${family} uses a bundled WOFF2 font`);
      const font = await call(fontPath);
      assert.equal(font.status, 200);
      assert.equal(Buffer.from(await font.arrayBuffer()).subarray(0, 4).toString(), "wOF2");
    }
    for (const name of ["IBM-Plex-Sans", "IBM-Plex-Sans-JP", "IBM-Plex-Mono"]) {
      const license = await call(`/_next/static/licenses/${name}.txt`);
      assert.equal(license.status, 200);
      assert.match(await license.text(), /SIL OPEN FONT LICENSE/);
    }
    const action = loginHtml.match(/name="(\$ACTION_ID_[^"]+)"/); assert(action, "Actual Next server action form is rendered");
    const loginAction = actionBody(action[1]);
    const start = await call("/login", { method: "POST", headers: { Origin: SETTINGS.origin, "Content-Type": loginAction.contentType }, body: loginAction.body });
    assert.equal(start.status, 303, JSON.stringify({ location: start.headers.get("location"),
      response: (await start.clone().text()).slice(0, 220), diagnostic: diagnostics.slice(-700) }));
    const target = new URL(start.headers.get("location")!);
    assert.equal(target.origin, "https://accounts.google.com"); assert.equal(target.searchParams.get("redirect_uri"), SETTINGS.origin + "/api/auth/callback/google");
    assert.equal(target.searchParams.get("client_id"), ENV.V1_GOOGLE_CLIENT_ID);
    assert.equal(target.searchParams.get("code_challenge_method"), "S256"); assert(target.searchParams.get("state")); assert(target.searchParams.get("nonce"));
    for (const cookie of start.headers.getSetCookie()) { assert.match(cookie, /^__Host-ocean-v1-/); assert.match(cookie, /Secure/i); assert.match(cookie, /HttpOnly/i); assert.doesNotMatch(cookie, /Domain=/i); }
    // Never follow the Google URL: provider/network acceptance is a separate gate.
    const noSession = await call("/v1/runtime"); assert.equal(noSession.status, 401); assert.equal(runtimeCalls, 0);
    const cookie = await encode({ token: { sub: IDENTITY.subject, v1Identity: IDENTITY }, secret: SETTINGS.authSecret, salt: SESSION_COOKIE, maxAge: 3600 });
    const sessionHeaders = { Cookie: SESSION_COOKIE + "=" + cookie };
    const signedIn = await call("/api/auth/session", { headers: sessionHeaders }); assert.equal(signedIn.status, 200);
    assert.deepEqual((await signedIn.json()).v1Identity, IDENTITY);
    const runtime = await call("/v1/runtime", { headers: sessionHeaders }); assert.equal(runtime.status, 200);
    assert.deepEqual(await runtime.json(), { fixture: "actual-private-http-boundary-only" }); assert.equal(runtimeCalls, 1); assert(meCalls >= 2);
    const submission = await call("/catalogue/list", { method: "POST", headers: { ...sessionHeaders, Origin: SETTINGS.origin, "Content-Type": "application/json" }, body: "{}" });
    assert.equal(submission.status, 403);
    assert.deepEqual(await submission.json(), { error: { code: "readonly_stage" } });
    assert.equal(submissionCalls, 1);
    // Next keeps only the first 10 MB of a body that passes the middleware unless told otherwise, and says nothing to the sender.
    const upload = (bytes: number) => call("/my-data/upload", { method: "POST", headers: { ...sessionHeaders, Origin: SETTINGS.origin, "Content-Type": "application/json" }, body: "x".repeat(bytes) });
    const largest = await upload(13_985_109); assert.equal(largest.status, 200); assert.deepEqual(await largest.json(), { bytes: 13_985_109 });
    assert.equal((await upload(13_985_110)).status, 413);
    const page = await call("/", { headers: sessionHeaders }); assert.equal(page.status, 200);
    const html = await page.text(); assert.match(html, /Sign out/); assert.doesNotMatch(html, /Local C26 acceptance|synthetic TEST accounts/);
    const signout = html.match(/name="(\$ACTION_ID_[^"]+)"/); assert(signout);
    const logoutAction = actionBody(signout[1]);
    const rejectedMutation = await call("/", { method: "POST", headers: { ...sessionHeaders, Origin: "https://oceaninfobio.com", "Content-Type": logoutAction.contentType }, body: logoutAction.body });
    assert.equal(rejectedMutation.status, 403);
    const loggedOut = await call("/", { method: "POST", headers: { ...sessionHeaders, Origin: SETTINGS.origin, "Content-Type": logoutAction.contentType }, body: logoutAction.body });
    assert.equal(loggedOut.status, 303); assert.equal(new URL(loggedOut.headers.get("location")!, SETTINGS.origin).pathname, "/login");
    assert(loggedOut.headers.getSetCookie().some(c => c.startsWith(SESSION_COOKIE + "=") && /Max-Age=0/i.test(c)));
    account = "unchecked";
    const session = await call("/api/auth/session", { headers: sessionHeaders });
    assert.equal((await session.json()).v1Identity, undefined);
    assert(session.headers.getSetCookie().every(c => !/Max-Age=0/i.test(c)));
    for (const [path, init] of [["/v1/runtime", {}], ["/catalogue/list", { method: "POST", body: "{}" }]] as const) {
      const unchecked = await call(path, { ...init, headers: { ...sessionHeaders, Origin: SETTINGS.origin, "Content-Type": "application/json" } });
      assert.equal(unchecked.status, 503); assert.equal((await unchecked.json()).error.code, "account_check_unavailable");
    }
    assert.equal(runtimeCalls, 1); assert.equal(submissionCalls, 1);
    assert.equal((await call("/", { headers: sessionHeaders })).status, 200);
    assert.match(await (await call("/login?error=Unavailable&lang=ja")).text(), /OCEANは一時的に利用できません/);
    assert.equal((await call("/no-such-page", { headers: sessionHeaders })).status, 404);
    const missing = await call("/no/such/page", { headers: sessionHeaders }); assert.equal(missing.status, 404);
    assert.match(await missing.text(), /Page not found/);
    account = "active";
    assert.equal((await call("/v1/runtime", { headers: sessionHeaders })).status, 200); assert.equal(runtimeCalls, 2);

    const early = await unfinished("/my-data/upload", { "Content-Type": "application/json" });
    assert.equal(early.status, 401); assert(early.seconds < 2);
    assert.equal((await unfinished("/login", { "Content-Type": loginAction.contentType, "Content-Length": "65537" })).status, 413);
    const late = await unfinished("/login", { "Content-Type": loginAction.contentType });
    assert.equal(late.status, 408); assert(late.seconds > 9 && late.seconds < 15);
    assert.equal((await call("/login")).status, 200);

    account = "suspended";
    const revoked = await call("/v1/runtime", { headers: sessionHeaders }); assert.equal(revoked.status, 401); assert.equal(runtimeCalls, 2);
    const revokedSubmission = await call("/catalogue/list", { method: "POST", headers: { ...sessionHeaders, Origin: SETTINGS.origin, "Content-Type": "application/json" }, body: "{}" });
    assert.equal(revokedSubmission.status, 401);
    assert.equal(submissionCalls, 1);
  } finally {
    child.kill("SIGTERM");
    if (child.exitCode === null && child.signalCode === null) await Promise.race([once(child, "exit"), new Promise(resolve => setTimeout(resolve, 5000))]);
    if (child.exitCode === null && child.signalCode === null) { child.kill("SIGKILL"); await once(child, "exit"); }
    await new Promise<void>(resolve => backend.close(() => resolve()));
    assert(child.exitCode !== null || child.signalCode !== null, "Owned Next process is terminated");
  }
});
