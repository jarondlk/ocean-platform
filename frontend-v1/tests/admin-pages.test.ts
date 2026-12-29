/** The administration pages over invented API replies, and the preview's sample administration. */
import assert from "node:assert/strict";
import test from "node:test";
import { api, browser, load, open } from "./draw.ts";

const { AdminArea } = load("system-evaluation"), { AdminView } = load("admin-view");
const person = (id: string, over: object = {}) => ({ id, email: `${id}@example.org`, display_name: null, role: "researcher", account_type: "internal", status: "active", created_at: "2026-12-01T00:00:00Z", last_login_at: null, ...over });
const invitation = (id: string, status: string, over: object = {}) => ({ id, email: `${id}@example.org`, role: "viewer", account_type: "internal", status, expires_at: "2027-01-10T00:00:00Z", accepted_at: null, created_at: "2026-12-20T00:00:00Z", ...over });
const users = [person("ben", { own_data: { datasets: 2, bytes: 2048 } }), person("cat", { status: "suspended" }), person("ann", { role: "admin", display_name: "Ann" })];
const people = { self_id: "ann", users, invitations: [invitation("new", "pending"), invitation("old", "expired"), invitation("ben", "accepted")] };
const activity = { events: [{ id: "e1", at: "2026-12-20T00:00:00Z", action: "admin.user_updated", actor: "ann@example.org", target_type: "user", target_id: "cat", email: "cat@example.org", role: null, changes: { status: { from: "active", to: "suspended" } } }] };

async function visit(replies: Record<string, unknown>, props: object = {}) {
  const place = browser(), { fetcher, asked } = api({ "/admin/users/list": people, "/admin/users/activity": activity, ...replies });
  const all = { locale: "en", fetcher, ...props }, page = await open(AdminArea, all);
  return { page, place, changes: () => asked.filter(([path]) => !/list|activity|latest/.test(path)), japanese: () => page.update({ ...all, locale: "ja" }) };
}

test("the people page lists everyone, open invitations and what was changed", async () => {
  const { page, japanese } = await visit({});
  assert.equal(page.text("h1"), "People & access"); assert.match(page.html(), /2 active people · 1 pending invitation/);
  const html = page.html(); assert.ok(html.indexOf("Ann") < html.indexOf("ben@example.org")); assert.match(html, /My data: 2 datasets, 2 KB/); assert.match(html, /Your account/);
  assert.match(html, /new@example\.org<\/strong><small>Viewer · Waiting/); assert.match(html, /old@example\.org<\/strong><small>Viewer · Expired/); assert.equal(html.match(/<strong>ben@example\.org/g)?.length, 1); // an accepted invitation isn't open
  assert.match(html, /cat@example\.org: suspended/); assert.match(html, /by ann@example\.org/);
  await japanese(); assert.equal(page.text("h1"), "メンバーとアクセス"); assert.match(page.html(), /停止中/);
});

test("suspending asks first, and a refused change is explained", async () => {
  const { page, changes } = await visit({ "/admin/users/update": ({ id, status }: any) => status === "suspended" ? { user: person(id, { status }) } : 409 });
  await page.click("Suspend ben@example.org"); assert.equal(changes().length, 0); assert.match(page.html(), /Suspend\?/);
  await page.click("Cancel"); assert.doesNotMatch(page.html(), /Suspend\?/);
  await page.click("Suspend ben@example.org"); await page.click("Suspend");
  assert.deepEqual(changes(), [["/admin/users/update", { id: "ben", status: "suspended" }]]); assert.match(page.html(), /role="status">Suspended ben@example\.org\./);
  await page.click("Reactivate cat@example.org"); assert.match(page.html(), /role="alert">That didn't work/);
  await page.click("Dismiss"); assert.doesNotMatch(page.html(), /That didn't work/);
});

test("an invitation needs a full address, and gives a message to send", async () => {
  const { page, changes } = await visit({ "/admin/invitations/create": ({ email, role }: any) => ({ invitation: invitation("i", "pending", { email, role }) }), "/admin/invitations/revoke": ({ id }: any) => ({ invitation: invitation(id, "revoked") }) });
  await page.change("Google email", "someone"); await page.submit(); assert.equal(changes().length, 0); assert.match(page.html(), /Enter a full email address/);
  await page.change("Google email", "someone@example.org"); await page.change("Role", "admin"); assert.match(page.html(), /Administrators can invite/);
  await page.submit(); assert.deepEqual(changes().at(-1), ["/admin/invitations/create", { email: "someone@example.org", role: "admin", expires_in_days: 14, account_type: "internal" }]);
  assert.match(page.html(), /someone@example\.org can now sign in/); assert.match(page.html(), /aria-label="Invitation message"[^>]*>[^<]*https:\/\/oceaninfobio\.com/);
  await page.click("Done"); assert.doesNotMatch(page.html(), /can now sign in/);
  await page.click("Withdraw new@example.org"); assert.deepEqual(changes().at(-1), ["/admin/invitations/revoke", { id: "new" }]);
});

test("a failed load can be tried again, and lost access is passed on", async () => {
  let fails = true, lost = 0;
  const { page } = await visit({ "/admin/users/list": () => fails ? 503 : people, "/admin/users/activity": 503 });
  assert.match(page.html(), /role="alert"/); fails = false; await page.click("Try again");
  assert.match(page.html(), /ben@example\.org/); assert.match(page.html(), /The activity log couldn't be loaded/);
  await visit({ "/admin/users/list": 403 }, { onAccessLost: () => lost++ }); assert.equal(lost, 1);
});

const rate = (value: number, n = 40) => ({ value, low: value - 0.05, high: Math.min(1, value + 0.03), n, interval: "wilson", group: "g", label: "l", kind: "rate" });
const item = (id: string, scores: object, over: object = {}) => ({ id, category: "sst_mean", lang: "en", question: `Question ${id}?`, answerable: true, expected: ["14.2 °C"], expected_tools: ["sst"], answer: "It was 9 °C.", answer_truncated: false,
  tool_calls: [{ name: "sst", args: { year: 2023 }, error: null }], sources: [], seconds: 4, outcome_error: null, scores, judge: null, ...over });
const evaluation = { available: true, generated_at: "2026-12-03T05:00:00+00:00", history: [],
  run: { revision: "abc1234", dirty: false, model: "invented-model", judge_model: null, questions: { version: "v2", count: 2, sha256: "a".repeat(64) }, data_sha256: "b".repeat(64), limited: true, wall_seconds: 120, host: "test" },
  summary: { primary: { execution_accuracy: rate(0.9), tool_recall: rate(0.95) }, judged: {}, operations: { latency_p50: 8, latency_p95: 23, tool_calls_mean: 1.5, errors: 0, questions: 2, tool_errors: 0, input_tokens: 1000, output_tokens: 200 } },
  breakdowns: { category: { sst_mean: { n: 40, execution_accuracy: rate(0.9) } }, lang: { en: { n: 20, execution_accuracy: rate(0.9) }, ja: { n: 20, execution_accuracy: null } }, source: {} },
  items: [item("right", { execution_accuracy: true }), item("wrong", { execution_accuracy: false, ungrounded_numbers: ["9"], number_grounding: 0 })] };

test("the evaluation page shows the last run and only the questions to look at", async () => {
  const { page, place, japanese } = await visit({ "/admin/evaluation/latest": evaluation });
  await page.click("System evaluation"); assert.match(place.went.at(-1)!, /#evaluation$/); assert.equal(page.text("h1"), "System evaluation");
  assert.match(page.html(), /2 questions · invented-model · code abc1234/); assert.match(page.html(), /partial run/); assert.match(page.html(), /Not measured in this run/);
  assert.match(page.html(), /Questions to look at \(1 of 2\)/); assert.match(page.html(), /Question wrong\?/); assert.doesNotMatch(page.html(), /Question right\?/); assert.match(page.html(), /sst\(year=2023\)/);
  await page.click("Language"); assert.deepEqual(page.rows().map((r) => r.slice(0, 2)), [["English", "20"], ["Japanese", "20"]]); assert.ok(page.rows()[1].includes("—"));
  await japanese(); assert.match(page.html(), /確認が必要な質問（2件中1件）/);
  const { page: none } = await visit({ "/admin/evaluation/latest": { available: false } }); await none.click("System evaluation"); assert.match(none.html(), /No evaluation has been run yet/);
  const { page: failed } = await visit({ "/admin/evaluation/latest": 503 }); await failed.click("System evaluation"); assert.match(failed.html(), /results couldn't be loaded/);
});

test("the preview's administration opens every area for an administrator, and none for others", async () => {
  browser();
  const feedback = [{ id: "f1", category: "idea", message: "More charts", createdAt: 1_760_000_000_000, status: "new" }], triaged: string[][] = [];
  const props = { locale: "en", canAdmin: true, feedback, onFeedbackStatus: (id: string, status: string) => triaged.push([id, status]) };
  const page = await open(AdminView, props);
  assert.equal(page.text("h1"), "Administration"); assert.match(page.html(), /Saved in this browser/); assert.match(page.html(), /Local simulation/);
  for (const [tab, shows] of [["Users & invitations", /coast@ocean\.example/], ["Feedback1", /More charts/], ["Database", /Local fixture collections/], ["Catalogue & retention", /Snapshot inventory/], ["System & settings", /Disconnected/], ["Audit & debug", /snapshot\.loaded/]] as const) {
    await page.click(tab); assert.match(page.html(), shows, tab);
  }
  await page.click("Users & invitations"); await page.change("Synthetic email", "guest@ocean.example"); await page.submit();
  assert.match(page.html(), /Demo invitation created\. No email sent/); assert.match(page.html(), /<td>guest@ocean\.example/);
  await page.click("Undo last change"); assert.doesNotMatch(page.html(), /<td>guest@ocean\.example/);
  await page.update({ ...props, locale: "ja" }); assert.equal(page.text("h1"), "管理ダッシュボード");
  const closed = await open(AdminView, { ...props, canAdmin: false }); assert.doesNotMatch(closed.html(), /coast@ocean\.example|More charts/); assert.match(closed.html(), /\w/);
});
