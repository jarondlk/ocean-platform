import assert from "node:assert/strict";
import test from "node:test";
import { createAdminClient, describeEvent, failureText, formatWhen, invitationMessage, looksLikeEmail, openInvitations, ownDataText, parsePeople, siteUrl, sortPeople, type Invitation, type Person } from "../src/people-admin-model.ts";

const person = (id: string, email: string, extra: Partial<Person> = {}): Person => ({ id, email, display_name: null, role: "researcher", account_type: "internal", status: "active", created_at: null, last_login_at: null, ...extra });
const invite: Invitation = { id: "i1", email: "guest@example.com", role: "viewer", account_type: "internal", status: "pending", expires_at: "2026-12-17T03:00:00+00:00", accepted_at: null, created_at: null };

test("the people list parses and refuses anything malformed", () => {
  const value = { users: [person("u1", "a@x.jp")], invitations: [invite], self_id: "u1" };
  assert.ok(parsePeople(structuredClone(value)));
  assert.equal(parsePeople({ ...value, users: [{ ...person("u1", "a"), role: "owner" }] }), null);
  assert.equal(parsePeople({ ...value, invitations: [{ ...invite, status: "lost" }] }), null);
  assert.equal(parsePeople({ ...value, self_id: 1 }), null);
});

test("the space a person uses for their own data is shown, if any", () => {
  const own = (datasets: number, bytes: number) => person("u", "a@x.jp", { own_data: { datasets, bytes } });
  assert.equal(ownDataText(own(2, 1536 * 1024), "en"), "My data: 2 datasets, 1.5 MB"); assert.equal(ownDataText(own(1, 2048), "ja"), "マイデータ：1件、2 KB");
  for (const none of [person("u", "a@x.jp"), own(0, 0)]) assert.equal(ownDataText(none, "en"), "");
  assert.ok(parsePeople({ users: [own(1, 5)], invitations: [], self_id: "u" }));
  assert.equal(parsePeople({ users: [{ ...own(1, 5), own_data: { datasets: "1" } }], invitations: [], self_id: "u" }), null);
});

test("the client posts JSON to fixed paths and reports the API's error code", async () => {
  const calls: [string, string][] = [];
  const client = createAdminClient(async (input, init) => {
    calls.push([input, String(init?.body)]);
    if (input.endsWith("create")) return Response.json({ error: { code: "already_member", message: "x" } }, { status: 409 });
    return Response.json({ invitation: { ...invite, status: "revoked" } });
  });
  const failed = await client.invite({ email: "a@x.jp", role: "viewer", expires_in_days: 7 });
  assert.deepEqual(failed, { ok: false, error: { code: "already_member", message: "x", status: 409 } });
  assert.equal((await client.revoke("i1")).ok, true);
  assert.deepEqual(calls, [["/admin/invitations/create", '{"email":"a@x.jp","role":"viewer","expires_in_days":7,"account_type":"internal"}'], ["/admin/invitations/revoke", '{"id":"i1"}']]);
  const offline = createAdminClient(async () => { throw new Error("offline"); });
  assert.equal(((await offline.people()) as any).error.code, "network");
});

test("you come first, then active administrators; used invitations drop out", () => {
  const users = [person("b", "b@x.jp"), person("c", "c@x.jp", { status: "suspended", role: "admin" }), person("a", "a@x.jp", { role: "admin" }), person("me", "z@x.jp")];
  assert.deepEqual(sortPeople(users, "me").map((u) => u.id), ["me", "a", "b", "c"]);
  assert.deepEqual(openInvitations([invite, { ...invite, id: "i2", status: "accepted" }]).map((i) => i.id), ["i1"]);
});

test("messages, times and activity read plainly in both languages", () => {
  assert.ok(looksLikeEmail(" a.b@example.co.jp ") && !looksLikeEmail("a@b") && !looksLikeEmail("a b@c.jp"));
  const message = invitationMessage(invite, "en");
  assert.match(message, /Open https:\/\/oceaninfobio\.com /); assert.match(message, /guest@example\.com/); assert.match(message, /17 Dec 2026/);
  assert.match(invitationMessage(invite, "ja"), /2026年12月17日/);
  const now = Date.parse("2026-12-03T10:00:00Z");
  assert.equal(formatWhen(null, "en", now), "Never");
  assert.equal(formatWhen("2026-12-03T09:55:00Z", "en", now), "5 min ago");
  assert.equal(formatWhen("2026-12-03T07:00:00Z", "ja", now), "3時間前");
  assert.equal(describeEvent({ id: "1", at: null, action: "admin.user_updated", actor: "me@x.jp", target_type: "user", target_id: "u", email: "b@x.jp", role: null, changes: { role: { from: "viewer", to: "admin" }, status: { from: "active", to: "suspended" } } }, "en"), "b@x.jp: role → administrator, suspended");
  assert.equal(describeEvent({ id: "2", at: null, action: "admin.invitation_created", actor: null, target_type: null, target_id: null, email: "g@x.jp", role: "viewer", changes: null }, "en"), "Invited g@x.jp as viewer");
  assert.match(failureText({ code: "admin_unavailable", message: "Administration needs a database update before it can be used", status: 503 }, "en"), /one-time database update/);
  assert.match(failureText({ code: "last_admin", message: "", status: 409 }, "ja"), /管理者/);
});

test("invitations point to the address the admin page is served from", () => {
  const saved = Object.getOwnPropertyDescriptor(globalThis, "location");
  try {
    for (const [origin, expected] of [["https://beta.oceaninfobio.com", "https://beta.oceaninfobio.com"],
      ["https://oceaninfobio.com", "https://oceaninfobio.com"], ["https://dev.oceaninfobio.com", "https://dev.oceaninfobio.com"], ["https://evil.invalid", "https://oceaninfobio.com"]]) {
      Object.defineProperty(globalThis, "location", { value: { origin }, configurable: true });
      assert.equal(siteUrl(), expected);
    }
  } finally {
    if (saved) Object.defineProperty(globalThis, "location", saved); else delete (globalThis as { location?: unknown }).location;
  }
});
