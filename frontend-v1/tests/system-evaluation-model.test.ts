import assert from "node:assert/strict";
import test from "node:test";
import {
  barFraction, createEvaluationClient, failureKinds, failures, formatInterval, formatValue, metricName, parseEvaluation, trend, verdict,
  type Item, type Summary,
} from "../src/system-evaluation-model.ts";

const item = (id: string, scores: Item["scores"], extra: Partial<Item> = {}): Item => ({
  id, category: "sst_mean", lang: "en", question: `Q ${id}`, answerable: true, expected: [], expected_tools: [], answer: "", answer_truncated: false,
  tool_calls: [], sources: [], seconds: 1, outcome_error: null, scores, judge: null, ...extra,
});
const document = {
  available: true, generated_at: "2026-12-03T05:00:00+00:00",
  run: { revision: "abc", dirty: false, model: "m", judge_model: "j", questions: { version: "v", count: 1, sha256: "a".repeat(64) }, data_sha256: "b".repeat(64), limited: false, wall_seconds: 60, host: "local" },
  summary: { primary: {}, judged: {}, operations: {} }, breakdowns: { category: {}, lang: {}, source: {} },
  items: [item("1", {})], history: [],
};

test("results parse; an empty store is not an error; malformed ones are refused", () => {
  assert.ok(parseEvaluation(structuredClone(document)));
  assert.equal(parseEvaluation({ available: false }), null);
  assert.equal(parseEvaluation({ ...document, items: [{ id: 1 }] }), undefined);
  assert.equal(parseEvaluation({ ...document, summary: null }), undefined);
  assert.equal(parseEvaluation("x"), undefined);
});

test("the client posts to the fixed path and reports failures", async () => {
  const calls: string[] = [];
  const ok = createEvaluationClient((async (path: string) => { calls.push(path); return new Response(JSON.stringify(document)); }) as any);
  const result = await ok.latest();
  assert.ok(result.ok && result.value?.run.model === "m");
  assert.deepEqual(calls, ["/admin/evaluation/latest"]);
  const denied = createEvaluationClient((async () => new Response(JSON.stringify({ error: { code: "access_denied" } }), { status: 403 })) as any);
  assert.deepEqual(await denied.latest(), { ok: false, error: { code: "access_denied", status: 403 } });
  const offline = createEvaluationClient((async () => { throw new Error("down"); }) as any);
  assert.deepEqual(await offline.latest(), { ok: false, error: { code: "network", status: 0 } });
});

test("values, intervals and verdicts read the right way round", () => {
  const rate: Summary = { value: 0.874, low: 0.81, high: 0.92, n: 112, interval: "wilson", group: "answer", label: "", kind: "rate" };
  assert.equal(formatValue(rate, "en"), "87%");
  assert.equal(formatInterval(rate, "en"), "95% CI 81–92% · n = 112");
  assert.equal(verdict("execution_accuracy", rate), "fair");
  assert.equal(verdict("false_refusal", { ...rate, value: 0.03 }), "good");
  const score: Summary = { ...rate, value: 4.25, low: 4, high: 4.5, kind: "score5", interval: "bootstrap" };
  assert.equal(formatValue(score, "ja"), "4.3 / 5");
  assert.equal(barFraction(5, "score5"), 1);
  assert.equal(barFraction(1, "score5"), 0);
  assert.equal(metricName("execution_accuracy", "ja"), "回答の正解率");
});

test("failures are grouped by what went wrong", () => {
  const items = [
    item("ok", { execution_accuracy: true, tool_recall: true, ungrounded_numbers: [] }),
    item("wrong", { execution_accuracy: false, tool_recall: false, ungrounded_numbers: ["13.9"] }),
    item("declined", { abstention_correct: false }, { answerable: false }),
    item("error", {}, { outcome_error: "ServiceUnavailable" }),
  ];
  assert.deepEqual(failureKinds(items[1]), ["wrong", "ungrounded", "retrieval"]);
  assert.deepEqual(failures(items, "all").map((i) => i.id), ["wrong", "declined", "error"]);
  assert.deepEqual(failures(items, "abstention").map((i) => i.id), ["declined"]);
});

test("trend keeps numeric points in order", () => {
  const history = [{ generated_at: "a", revision: "r", model: "m", execution_accuracy: 0.8 }, { generated_at: "b", revision: "r", model: "m", execution_accuracy: null },
    { generated_at: "c", revision: "r", model: "m", execution_accuracy: 0.9 }];
  assert.deepEqual(trend(history, "execution_accuracy"), [0.8, 0.9]);
});
