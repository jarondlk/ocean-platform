import assert from "node:assert/strict";
import test from "node:test";
import { inlinePieces } from "../src/markdown-inline.ts";

const shape = (text: string) => inlinePieces(text).map((p) => p.kind === "text" ? p.text : `${p.kind}(${p.text})`);

test("bold italic species names lose their markers", () => {
  assert.deepEqual(shape("is ***Mugil cephalus*** (flathead grey mullet)"), ["is ", "strong-em(Mugil cephalus)", " (flathead grey mullet)"]);
});

test("an italic note may hold italic names and closes on its own marker", () => {
  assert.deepEqual(shape("*(Note: the genus *Acanthopagrus* was found, but *Mugil cephalus* ranks first.)*"),
    ["em((Note: the genus *Acanthopagrus* was found, but *Mugil cephalus* ranks first.))"]);
  assert.deepEqual(shape("**Detected in *Mugil* samples:** 43"), ["strong(Detected in *Mugil* samples:)", " 43"]);
  assert.deepEqual(shape("*the **main** finding*"), ["em(the **main** finding)"]);
});

test("ordinary bold, italic, code and links still work", () => {
  assert.deepEqual(shape("**109 of 254 samples** (42.9%)"), ["strong(109 of 254 samples)", " (42.9%)"]);
  assert.deepEqual(shape("a *b* c _d_ `e_f`"), ["a ", "em(b)", " c ", "em(d)", " ", "code(e_f)"]);
  assert.deepEqual(inlinePieces("[MUR](https://example.org/mur)"), [{ kind: "link", text: "MUR", href: "https://example.org/mur" }]);
});

test("stars and underscores that are not emphasis stay as text", () => {
  assert.deepEqual(shape("2 * 3 * 4"), ["2 * 3 * 4"]);
  assert.deepEqual(shape("tables edna_samples and edna_detections"), ["tables edna_samples and edna_detections"]);
  assert.deepEqual(shape("p < 0.05*"), ["p < 0.05*"]);
  assert.deepEqual(shape("[x](javascript:alert(1))"), ["[x](javascript:alert(1))"]);
});
