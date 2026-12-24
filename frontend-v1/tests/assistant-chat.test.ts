import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";
import * as myData from "../src/my-data.ts";

const require = createRequire(import.meta.url);
function load(file: string, deps: Record<string, unknown> = {}) {
  const module = { exports: {} as Record<string, any> };
  const code = ts.transpileModule(readFileSync(new URL(`../src/${file}`, import.meta.url), "utf8"), { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX } }).outputText;
  new Function("require", "module", "exports", code)((name: string) => name.endsWith(".css") ? {} : deps[name] ?? require(name), module, module.exports);
  return module.exports;
}
const markdown = load("markdown.tsx", { "./markdown-inline": load("markdown-inline.ts") });
const ednaModel = load("edna-model.ts");
const figures = load("answer-figures.ts", { "./edna-model.ts": ednaModel });
const figureView = load("answer-figures-view.tsx", { "./catalogue-map": load("catalogue-map.tsx"), "./edna-charts": load("edna-charts.tsx", { "./edna-model": ednaModel }), "./edna-model": ednaModel, "./answer-figures": figures });
const store = load("chat-store.ts");
const chat = load("assistant-chat.tsx", { "./markdown": markdown, "./my-data": myData, "./chat-store": store, "./chat-sync": load("chat-sync.ts", { "./answer-figures.ts": figures, "./chat-store": store }), "./source-register": load("source-register.ts"), "./answer-estimate": load("answer-estimate.ts"), "./answer-figures": figures, "./answer-figures-view": figureView });
const html = (text: string) => renderToStaticMarkup(React.createElement(markdown.Markdown, { text }));

test("markdown renders tables, lists and emphasis, and never raw HTML", () => {
  const out = html("**216** sites <img src=x onerror=alert(1)>\n\n| Taxon | Samples |\n| --- | --- |\n| *Sebastes* | 106 of 120 |\n\n- one\n- two\n\n1. first");
  assert.match(out, /<strong>216<\/strong>/); assert.match(out, /&lt;img src=x onerror=alert\(1\)&gt;/); assert.doesNotMatch(out, /<img/);
  assert.match(out, /<table>.*<th scope="col">Taxon<\/th>.*<em>Sebastes<\/em>.*106 of 120/s);
  assert.match(out, /<ul><li>one<\/li><li>two<\/li><\/ul>/); assert.match(out, /<ol><li>first<\/li><\/ol>/);
});
test("bold-italic species names render without stray markers", () => {
  const out = html("is ***Mugil cephalus*** (mullet). *(Note: the genus *Acanthopagrus* too.)*");
  assert.match(out, /<strong><em>Mugil cephalus<\/em><\/strong>/); assert.match(out, /<em>\(Note: the genus <em>Acanthopagrus<\/em> too.\)<\/em>/);
  assert.doesNotMatch(out, /\*/);
});
test("links open only http(s) addresses", () => {
  assert.match(html("[ANEMONE](https://db.anemone.bio/)"), /<a href="https:\/\/db.anemone.bio\/" target="_blank" rel="noreferrer noopener">ANEMONE<\/a>/);
  assert.doesNotMatch(html("[x](javascript:alert(1))"), /<a /);
});
test("stream reader splits events across chunk boundaries", async () => {
  const parts = ['{"type":"tool","name":"overview"}\n{"type":"te', 'xt","delta":"日本"}\n', '{"type":"done"}'];
  const body = new ReadableStream<Uint8Array>({ start(c) { for (const p of parts) c.enqueue(new TextEncoder().encode(p)); c.close(); } });
  const events = []; for await (const event of chat.readEvents(body)) events.push(event);
  assert.deepEqual(events.map((e: any) => e.type), ["tool", "text", "done"]); assert.equal(events[1].delta, "日本");
});
test("every assistant tool has a plain label in both languages", () => {
  const tools = /TOOL_NAMES = \(([^)]+)\)/.exec(readFileSync(new URL("../../assistant/tools.py", import.meta.url), "utf8"))![1].match(/"([a-z_]+)"/g)!.map(t => t.slice(1, -1));
  const own = /OWN_TOOL_NAMES = \(([^)]+)\)/.exec(readFileSync(new URL("../../assistant/own_data.py", import.meta.url), "utf8"))![1].match(/"([a-z_]+)"/g)!.map(t => t.slice(1, -1));
  assert.equal(own.length, 5);
  for (const name of [...tools, ...own]) for (const locale of ["en", "ja"]) assert.notEqual(chat.toolLabel(name, locale), name, `${name} ${locale}`);
});
test("a person's own dataset is named as theirs among the sources", () => {
  const id = "a".repeat(32), sources = [{ name: "ANEMONE", url: "https://db.anemone.bio/", id: "anemone" }, { name: "ANEMONE", url: null, id: `my-data-${id}` }];
  for (const locale of ["en", "ja"]) {
    const out = renderToStaticMarkup(React.createElement(chat.AnswerSources, { sources, locale }));
    assert.match(out, locale === "en" ? /Your data: <a/ : /自分のデータ：<a/);
    assert.match(out, new RegExp(`view=data&amp;dataset=${id}`)); assert.equal(out.match(/assistant-source-record/g)!.length, 1);
  }
});
test("the chat says which own datasets it can use, and nothing when there are none", () => {
  const show = (datasets: object[]) => renderToStaticMarkup(React.createElement(chat.OwnInUse, { datasets, locale: "en" }));
  assert.equal(show([]), ""); assert.match(show([{ id: "a".repeat(32), name: "Survey" }]), /can also use your data: <a[^>]*>Survey</);
  assert.match(show([{ id: "a", name: "A" }, { id: "b", name: "B" }]), />2 datasets</);
});
test("empty chat shows examples and the review note; without a session the box is disabled", () => {
  const out = renderToStaticMarkup(React.createElement(chat.AssistantChat, { locale: "en", userId: "a" }));
  assert.match(out, /How many sampling locations are recorded in ANEMONE\?/); assert.match(out, /not scientifically reviewed/);
  assert.match(out, /<textarea[^>]*disabled=""/);
  assert.match(out, /aria-label="Your chats"/); assert.match(out, /New chat/); assert.match(out, /saved in this browser only/);
});

const home = load("home-view.tsx", { "./assistant-chat": chat });
test("home offers the chat, the catalogue, example questions and the data figures in both languages", () => {
  for (const locale of ["en", "ja"] as const) {
    const out = renderToStaticMarkup(React.createElement(home.HomeView, { locale, onAsk() {}, onBrowse() {}, canAsk: true, canBrowse: true }));
    assert.match(out, locale === "en" ? /Ask a question.*Browse the data/s : /質問する.*データを見る/s);
    assert.match(out, /3,155.*216.*2017–2023.*534/s);
    for (const example of chat.EXAMPLES) assert.ok(out.includes(example[locale === "en" ? 0 : 1].replace(/'/g, "&#x27;")));
    assert.match(out, locale === "en" ? /not scientifically reviewed/ : /科学的なレビューは受けていません/);
  }
  const off = renderToStaticMarkup(React.createElement(home.HomeView, { locale: "en", onAsk() {}, onBrowse() {}, canAsk: false, canBrowse: false }));
  assert.equal((off.match(/disabled=""/g) ?? []).length, 2 + chat.EXAMPLES.length);
});

test("charts of a person's own data say whose they are, and a comparison keeps both sides", () => {
  const share = { kind: "share", by: "month", taxon: "Engraulis japonicus", columns: [{ key: "6", samples: 4, detected: 1 }, { key: "7", samples: 2, detected: 2 }] };
  const map = { kind: "map", taxon: null, points: [{ label: "Mock Bay", lat: 38.31, lon: 141.52, samples: 3 }] };
  const compare = { kind: "compare", taxon: "Engraulis japonicus", site: "Mock Bay", radius_km: 25, months: [6, 7], yours: { samples: 3, detected: 2 }, ocean: { samples: 8, detected: 2 } };
  const own = (figure: unknown, more = {}) => ({ kind: "own", dataset: "My <b>survey</b>", figure, ...more });
  const draw = (list: unknown[], locale: string) => renderToStaticMarkup(React.createElement(figureView.AnswerFigures, { figures: figures.parseFigures(list), locale }));
  const en = draw([own(share), own(map, { not_shown: 1 }), own(compare)], "en");
  assert.equal(en.match(/Your data: My &lt;b&gt;survey/g)?.length, 3);
  assert.equal(en.match(/, beside OCEAN/g)?.length, 1);
  assert.match(en, /1 more of your sites is not on this map/);
  assert.match(en, /ec-column ec-own"[^>]*title="Your site: 2 of 3 samples/);
  assert.match(en, /ec-column"[^>]*title="OCEAN, within 25 km: 2 of 8 samples/);
  assert.match(en, /samples are from Jun, Jul\. The two may have been sampled differently/);
  assert.match(draw([own({ ...compare, months: null })], "ja"), /自分のデータ：.*OCEAN（25 km以内）.*全ての月/s);
  assert.doesNotMatch(draw([share], "en"), /ec-own|Your data/);
  // Unnamed, nested or impossible ones are dropped, and a comparison is never drawn without the name around it.
  assert.deepEqual(figures.parseFigures([own(own(share)), { ...own(share), dataset: 1 }, compare, own({ ...compare, yours: { samples: 1, detected: 2 } }), own({ ...compare, months: [13] })]), []);
});

test("answer figures draw the tool counts with labels in both languages", () => {
  const share = { kind: "share", by: "month", taxon: "Engraulis japonicus", columns: [{ key: "6", samples: 4, detected: 1 }, { key: "7", samples: 2, detected: 2 }] };
  const map = { kind: "map", taxon: null, points: [{ label: "Asamushi", lat: 40.9, lon: 140.86, samples: 3 }] };
  const sst = { kind: "sst", area: "Mutsu Bay", by: "month", points: [{ period: "2020-06", mean_c: 18.2 }, { period: "2020-07", mean_c: 21.4 }] };
  const en = renderToStaticMarkup(React.createElement(figureView.AnswerFigures, { figures: figures.parseFigures([share, map, sst]), locale: "en" }));
  assert.match(en, /Share of samples with Engraulis japonicus, by calendar month/);
  assert.match(en, /Jun.*25%|25%.*Jun/s);
  assert.match(en, /Asamushi: 3 samples/);
  assert.match(en, /Mean satellite sea-surface temperature at Mutsu Bay/);
  assert.match(en, /not written by the AI model/);
  const ja = renderToStaticMarkup(React.createElement(figureView.AnswerFigures, { figures: figures.parseFigures([share]), locale: "ja" }));
  assert.match(ja, /6月/);
  assert.equal(renderToStaticMarkup(React.createElement(figureView.AnswerFigures, { figures: [], locale: "en" })), "");
});

test("a chat saved in a newer format is not opened by this page, and one without a format is", async () => {
  const sync = load("chat-sync.ts", { "./answer-figures.ts": figures, "./chat-store": store });
  const saved = { id: "cabc", title: "t", created: 1, updated: 2, archived: false, messages: [{ role: "user", text: "hi" }] };
  const open = (chat: object) => sync.getChat(async () => Response.json({ chat }), "cabc");
  assert.equal((await open(saved)).chat.messages[0].text, "hi"); // from an API that doesn't send a format yet
  assert.equal((await open({ ...saved, format: store.CHAT_FORMAT })).ok, true);
  assert.deepEqual(await open({ ...saved, format: store.CHAT_FORMAT + 1 }), { ok: false, reason: "newer_format", status: 200 });
});
