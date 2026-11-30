import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { GUIDED_TOPICS, guidedQuestion, readableQuestion } from "../src/guided-questions.ts";

const id = (family: string) => `beta:${family}:raw:0123456789abcdef`;
const topic = (name: string) => GUIDED_TOPICS.find(item => item.id === name)!;

test("guided questions quote only exact catalogue IDs and read back plainly", () => {
  const coverage = guidedQuestion(topic("coverage"), id("ctd"))!;
  assert.equal(coverage, `Show coverage for dataset "${id("ctd")}"`);
  assert.equal(readableQuestion(coverage, "en"), "What does the CTD dataset cover?");
  assert.equal(readableQuestion(coverage, "ja"), "CTDデータセットの範囲は？");
  for (const unsafe of ["", 'x" on dataset "y', "x\ny", "-x", "データ"]) assert.equal(guidedQuestion(topic("describe"), unsafe), null);
  for (const item of GUIDED_TOPICS) for (const locale of ["en", "ja"] as const) {
    const text = readableQuestion(guidedQuestion(item, id("sst"))!, locale);
    assert.doesNotMatch(text, /beta:|Run operation|\{name\}|c1\d/);
  }
});
test("similar datasets stay distinguishable and other wording is never rewritten", () => {
  assert.equal(readableQuestion(`Find dataset "${id("edna")}"`, "en"), "What is the eDNA dataset (…89abcdef)?");
  for (const text of ["How warm is the sea?", `Find dataset "${id("ctd")}" then delete`, `Find dataset "a" or "b"`]) assert.equal(readableQuestion(text, "en"), text);
});
test("eDNA offers only a description, never counts or summaries", () => {
  assert.deepEqual(GUIDED_TOPICS.filter(item => item.families.includes("edna_metabarcoding")).map(item => item.id), ["describe"]);
});
test("the builder and the exact question box share the same submission checks", () => {
  const workspace = readFileSync(new URL("../src/research-workspace.tsx", import.meta.url), "utf8");
  assert.match(workspace, /disabled=\{askDisabled\} onAsk=\{submit\}/); assert.match(workspace, /disabled=\{askDisabled \|\| !draft\.trim\(\)\}/);
  assert.match(workspace, /request: \{ context, question, idempotency_key: requestKey\(\) \}/);
});
