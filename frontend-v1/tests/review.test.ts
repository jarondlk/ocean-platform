import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { INTERNALLY_REVIEWED, collectionLabel, reviewLabel, reviewState } from "../src/review.ts";

const summary = JSON.parse(readFileSync(new URL("../../catalogue_sources/catalogue_summary.json", import.meta.url), "utf8"));
const known = [...INTERNALLY_REVIEWED][0]!;

test("every dataset in the current catalogue shows as internally reviewed", () => {
  assert.deepEqual([...INTERNALLY_REVIEWED].sort(), summary.snapshots.map((s: { snapshot_id: string }) => s.snapshot_id).sort());
  assert.equal(summary.datasets.length, 42);
  for (const d of summary.datasets) assert.equal(reviewState(d.snapshot_id, d.review), "internal", d.id);
});
test("a new collection starts as not reviewed, and other sealed values are never upgraded", () => {
  assert.equal(reviewState("f".repeat(64), "not_reviewed"), "none");
  for (const value of ["rejected", "unknown", null]) assert.equal(reviewState(known, value), "none");
  assert.equal(reviewState("f".repeat(64), "approved"), "approved");
});
test("labels name an internal review, not a scientific approval", () => {
  assert.equal(reviewLabel("internal", "en"), "Internally reviewed"); assert.equal(reviewLabel("internal", "ja"), "内部レビュー済み");
  assert.equal(reviewLabel("none", "en"), "Not reviewed"); assert.equal(reviewLabel("none", "ja"), "未レビュー");
});
test("no covered collection name still says unreviewed", () => {
  for (const s of summary.snapshots) { assert.doesNotMatch(collectionLabel(s.snapshot_id, s.label, "en"), /unreviewed/i); assert.doesNotMatch(collectionLabel(s.snapshot_id, s.label, "ja"), /未審査/); }
  const label = { en: "New — unreviewed preview", ja: "新規 — 未審査のプレビュー" };
  assert.equal(collectionLabel("f".repeat(64), label, "en"), label.en);
});
