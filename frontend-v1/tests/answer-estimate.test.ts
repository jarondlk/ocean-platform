import { test } from "node:test";
import assert from "node:assert/strict";
import { estimateState, estimateText, parseEstimate } from "../src/answer-estimate.ts";

test("parses estimates and rejects bad ones", () => {
  assert.deepEqual(parseEstimate({ type: "estimate", seconds: 6, upper: 4 }, 1000), { seconds: 6, upper: 6, at: 1000 });
  assert.equal(parseEstimate({ type: "estimate", seconds: "x", upper: 4 }, 0), null);
  assert.equal(parseEstimate({ type: "estimate", seconds: -1, upper: 4 }, 0), null);
});

test("counts down, then almost done, then longer than usual", () => {
  const e = { seconds: 8, upper: 20, at: 0 };
  assert.deepEqual(estimateState(e, 0), { kind: "left", seconds: 8 });
  assert.deepEqual(estimateState(e, 3_200), { kind: "left", seconds: 5 });
  assert.deepEqual(estimateState(e, 7_000), { kind: "almost" });
  assert.deepEqual(estimateState(e, 21_000), { kind: "longer" });
  assert.equal(estimateText(e, 0, "en"), "about 8 s left");
  assert.equal(estimateText(e, 0, "ja"), "残り約8秒");
  assert.equal(estimateText(e, 21_000, "ja"), "通常より時間がかかっています");
});
