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
const hooks = load("page-hooks.ts", { "./my-data": myData });
const ctdModel = load("ctd-model.ts", { "./edna-model.ts": ednaModel });
const figures = load("answer-figures.ts", { "./edna-model.ts": ednaModel, "./my-data.ts": myData });
const figureView = load("answer-figures-view.tsx", { "./ctd-model": ctdModel, "./catalogue-map": load("catalogue-map.tsx"), "./edna-charts": load("edna-charts.tsx", { "./edna-model": ednaModel, "./page-hooks": hooks }), "./edna-model": ednaModel, "./answer-figures": figures });
const store = load("chat-store.ts");
const chat = load("assistant-chat.tsx", { "./page-hooks": hooks, "./application-shell": load("application-shell.tsx"), "./markdown": markdown, "./my-data": myData, "./chat-store": store, "./chat-sync": load("chat-sync.ts", { "./answer-figures.ts": figures, "./chat-store": store }), "./source-register": load("source-register.ts"), "./answer-estimate": load("answer-estimate.ts"), "./answer-figures": figures, "./answer-figures-view": figureView });
const html = (text: string) => renderToStaticMarkup(React.createElement(markdown.Markdown, { text }));

test("a code block keeps its lines and spaces, also while it is still arriving", () => {
  const drawing = "Month  Share\n\nJan    0% |\nAug  100% |█████";
  assert.equal(html("Before\n```text\n" + drawing + "\n```\nAfter **it**"),
    `<div class="md"><p>Before</p><pre tabindex="0"><code>${drawing}</code></pre><p>After <strong>it</strong></p></div>`);
  assert.equal(html("~~~\n# a\n| b |\n- <i>c</i>"), '<div class="md"><pre tabindex="0"><code># a\n| b |\n- &lt;i&gt;c&lt;/i&gt;</code></pre></div>');
  assert.equal(html("- one\n  ```\n  a\n    b\n  ```\n- two"), '<div class="md"><ul><li>one</li></ul><pre tabindex="0"><code>a\n  b</code></pre><ul><li>two</li></ul></div>');
  assert.equal(html("```"), '<div class="md"></div>');
  assert.equal(html("```one line``` stays text").includes("<pre"), false);
});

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
  assert.match(html("[ANEMONE](https://db.anemone.bio/)"), /<a href="https:\/\/db.anemone.bio\/" target="_blank" rel="noreferrer noopener">ANEMONE<small> \(<bdi>db.anemone.bio<\/bdi>\)<\/small><\/a>/);
  assert.doesNotMatch(html("[x](javascript:alert(1))"), /<a /);
});
test("a link says which site it leads to, unless its label does", () => {
  const { linkSite } = markdown;
  for (const label of ["https://db.anemone.bio/", "db.anemone.bio", "HTTPS://DB.anemone.bio/a?b", "www.db.anemone.bio"]) assert.equal(linkSite(label, "https://db.anemone.bio/x"), null, label);
  assert.equal(linkSite("https://db.anemone.bio/", "https://example.org/"), "example.org");
  assert.equal(linkSite("example.org.example.net", "https://example.org/"), "example.org");
  assert.equal(linkSite("db.anemone.bio", "https://db.anemone.bio@example.org/"), "example.org");
  assert.equal(linkSite("例え", "https://例え.jp/"), "xn--r8jz45g.jp");
  assert.equal(linkSite("broken", "https://%%%/"), "https://%%%/");
});
test("invisible characters that turn text round are left out, so the site of a link stays readable", () => {
  const out = html("[https://db.anemone.bio\u202e](https://example.org/) \u2067a\u2069 [産総研の「データ」](https://例え.jp/)");
  assert.doesNotMatch(out, /[\u202a-\u202e\u2066-\u2069]/);
  assert.match(out, />https:\/\/db.anemone.bio<small> \(<bdi>example.org<\/bdi>\)<\/small>/);
  assert.match(out, />産総研の「データ」<small> \(<bdi>xn--r8jz45g.jp<\/bdi>\)<\/small>/);
});
test("a mark reached by keyboard comes to rest below the hint", async () => {
  const pans: any[] = [], effects: (() => void)[] = [], heard: Record<string, () => void> = {};
  const element = { setAttribute() {}, removeAttribute() {}, matches: () => true, closest: () => null, addEventListener: (name: string, run: () => void) => { heard[name] = run; } };
  const chain = (own: object = {}): any => new Proxy(own, { get: (target: any, name) => name in target ? target[name] : name === "then" ? undefined : () => chain() });
  const leaflet = { map: () => chain({ attributionControl: chain(), panInside: (...call: unknown[]) => { pans.push(call); } }), tileLayer: () => chain(), latLngBounds: () => chain(), circleMarker: () => { const mark = chain({ getElement: () => element, bindTooltip: () => mark }); return mark; } };
  const react = { useRef: (value: unknown) => ({ current: value ?? {} }), useState: () => [true, () => undefined], useEffect: (run: () => void) => effects.push(run) };
  const { CatalogueMap } = load("catalogue-map.tsx", { react, leaflet });
  const [, hint] = CatalogueMap({ locale: "en", label: "Map", layers: { areas: [], places: [], sites: [{ lat: 35, lon: 139, count: 1, label: "A" }] } }).props.children;
  effects[0](); await new Promise(resolve => setImmediate(resolve)); heard.focus();
  const [place, { paddingTopLeft }] = pans[0];
  assert.deepEqual(place, [35, 139]);
  assert(paddingTopLeft[1] >= hint.props.style.top + 26 + 16); // one line of hint, and half a label
});
test("arrow keys go through the marks of a map and stop at its ends", () => {
  const { markAfter } = load("catalogue-map.tsx");
  assert.deepEqual(["ArrowRight", "ArrowDown", "ArrowLeft", "ArrowUp", "Home", "End", "Tab", "a"].map(key => markAfter(key, 1, 5)), [2, 2, 0, 0, 0, 4, null, null]);
  assert.equal(markAfter("ArrowLeft", 0, 5), 0); assert.equal(markAfter("ArrowRight", 4, 5), 4);
});
test("stream reader splits events across chunk boundaries", async () => {
  const parts = ['{"type":"tool","name":"overview"}\n{"type":"te', 'xt","delta":"日本"}\n', '{"type":"done"}'];
  const body = new ReadableStream<Uint8Array>({ start(c) { for (const p of parts) c.enqueue(new TextEncoder().encode(p)); c.close(); } });
  const events = []; for await (const event of chat.readEvents(body)) events.push(event);
  assert.deepEqual(events.map((e: any) => e.type), ["tool", "text", "done"]); assert.equal(events[1].delta, "日本");
});
test("a reply cut off before its end says so, even when part of it had arrived", () => {
  const tools = [{ name: "find_places", args: {} }];
  for (const [locale, said] of [["en", "The answer stopped before it was finished."], ["ja", "回答が途中で止まりました。"]]) {
    for (const text of ["", "Detected in 17 of"]) {
      const ended = chat.endReply({ role: "assistant", text, tools, status: "streaming" }, locale);
      assert.equal(ended.status, "error"); assert(ended.text.startsWith(said)); assert.deepEqual(ended.tools, tools);
    }
    const blank = renderToStaticMarkup(React.createElement(chat.ReplyText, { message: { role: "assistant", text: "", status: "error" }, locale }));
    assert(blank.includes(said));
  }
  const done = { role: "assistant", text: "Whole.", status: "done" };
  assert.equal(chat.endReply(done, "en"), done);
});

test("an answer the model could not finish says so, in saved copies too, and a whole one stays as it is", () => {
  assert.equal(chat.finished("Whole.", false, "en"), "Whole.");
  for (const [locale, said] of [["en", "This answer was cut off before its end."], ["ja", "この回答は途中で切れています。"]]) {
    assert.ok(chat.finished("Found in 17 of", true, locale).startsWith(`Found in 17 of\n\n*${said}`)); assert.ok(chat.finished("", true, locale).startsWith(`*${said}`));
  }
});

test("what went wrong with a reply is written once", () => {
  const show = (message: object) => renderToStaticMarkup(React.createElement(chat.ReplyText, { message, locale: "en", waiting: "Wait" }));
  assert.equal(show({ role: "assistant", text: "Stopped.", status: "error" }).split("Stopped.").length, 2);
  assert.equal(show({ role: "assistant", text: "", status: "streaming" }), "Wait");
  assert.equal(show({ role: "assistant", text: "Hi", status: "streaming" }), '<div class="md"><p>Hi</p></div>');
});

test("the height limit of My data's tables does not reach an answer's table", () => {
  const css = readFileSync(new URL("../src/assistant-chat.css", import.meta.url), "utf8");
  assert.match(css, /\.md \.md-table \{ max-height: none; \}/);
});

test("every assistant tool has a plain label in both languages", () => {
  const tools = /TOOL_NAMES = \(([^)]+)\)/.exec(readFileSync(new URL("../../assistant/tools.py", import.meta.url), "utf8"))![1].match(/"([a-z_]+)"/g)!.map(t => t.slice(1, -1));
  const own = [...readFileSync(new URL("../../assistant/own_data.py", import.meta.url), "utf8").matchAll(/(?:EDNA_TOOLS|CTD_TOOLS|LOGGER_TOOLS|OWN_TOOL_NAMES) = \(([^)]+)\)/g)].map(m => m[1]).join().match(/"([a-z_]+)"/g)!.map(t => t.slice(1, -1));
  assert.equal(own.length, 8);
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
  assert.match(out, /aria-label="Your chats"/); assert.match(out, /New chat/); assert.match(out, /Saved in this browser only/);
});

const home = load("home-view.tsx", { "./assistant-chat": chat });
test("home offers the chat, the catalogue, example questions and the data figures in both languages", () => {
  for (const locale of ["en", "ja"] as const) {
    const out = renderToStaticMarkup(React.createElement(home.HomeView, { locale, onAsk() {}, onBrowse() {}, canAsk: true, canBrowse: true }));
    assert.match(out, locale === "en" ? /Ask a question.*Browse the data/s : /質問する.*データを見る/s);
    assert.match(out, /3,155.*216.*2017–2023.*534/s);
    assert.match(out, locale === "en" ? /177 count twice.*positions; 316 named sites/s : /177試料は2件と計上.*地点名は316/s);
    for (const example of chat.EXAMPLES) assert.ok(out.includes(example[locale === "en" ? 0 : 1].replace(/'/g, "&#x27;")));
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

test("the taxa found in the most samples are drawn as named bars with their counts", () => {
  const top = { kind: "top", place: "Miyagi", samples: 36, taxa: [{ taxon: "Lateolabrax japonicus", rank: "species", detected: 26 }, { taxon: "Sebastes", rank: "genus", detected: 14 }, { taxon: "Gobiidae", rank: "family", detected: 9 }] };
  const draw = (list: unknown[], locale: string) => renderToStaticMarkup(React.createElement(figureView.AnswerFigures, { figures: figures.parseFigures(list), locale }));
  const en = draw([top], "en"), ja = draw([top], "ja");
  assert.match(en, /The 3 taxa found in the most samples: Miyagi/);
  assert.match(en, /title="Lateolabrax japonicus: 26 of 36 samples \(72%\)"/); assert.match(en, /width:72\.2\d*%/);
  assert.match(en, /class="ep-sci">Sebastes<\/span><span class="ep-rank">Genus/); assert.match(en, /<span>Gobiidae<\/span><span class="ep-rank">Family/);
  assert.match(en, /Share of the 36 samples examined/); assert.doesNotMatch(en, /ec-own/);
  assert.match(ja, /検出された試料が多い上位3分類群：Miyagi/); assert.match(ja, /36 試料中 26（72%）/);
  assert.match(draw([{ kind: "own", dataset: "Mine", figure: top }], "en"), /Your data: Mine.*ec-bars ec-own/s);
  assert.doesNotMatch(draw([{ ...top, place: null }], "en"), /most samples:/);
  const dated = { ...top, years: [2020, 2021, 2022, 2023], months: [6, 8], date_to: "2023-07-31" };
  assert.match(draw([dated], "en"), /most samples: Miyagi, 2020–2023, Jun, Aug, until 2023-07-31</);
  assert.match(draw([dated], "ja"), /：Miyagi、2020年～2023年、6月・8月、2023-07-31まで</);
  assert.deepEqual(figures.parseFigures([{ ...top, months: [13] }, { ...top, date_from: "June" }]), []);
  assert.deepEqual(figures.parseFigures([{ ...top, taxa: top.taxa.slice(0, 1) }, { ...top, samples: 20 }, { ...top, taxa: [{ taxon: 1, detected: 1 }, top.taxa[1]] }]), []);
});
test("a chart of a person's casts shows the mean and range by depth or month, with the unit", () => {
  const depth = { kind: "ctd", by: "depth", variable: "temperature", unit: "°C", station: "St <1>", depth_max_m: 20, casts: 2, stations: 1, first: "2024-06-01", last: "2024-07-02",
    groups: [{ key: "0-5", n: 4, mean: 17.5, min: 16, max: 19 }, { key: "5-10", n: 1, mean: 14, min: 14, max: 14 }, { key: "15-20", n: 2, mean: 11, min: 10.5, max: 11.5 }] };
  const month = { ...depth, by: "month", variable: "ph", unit: null, station: null, depth_max_m: null, groups: [{ key: "2024-06", n: 4, mean: 8.1, min: 8, max: 8.2 }, { key: "2024-07", n: 3, mean: 8, min: 8, max: 8 }] };
  const own = (figure: unknown) => ({ kind: "own", dataset: "Casts", not_shown: 0, figure });
  const draw = (figure: unknown, locale: string) => renderToStaticMarkup(React.createElement(figureView.AnswerFigures, { figures: figures.parseFigures([own(figure)]), locale }));
  const en = draw(depth, "en"), ja = draw(depth, "ja");
  assert.match(en, /Your data: Casts/); assert.match(en, /Temperature \(°C\) by depth at St &lt;1&gt;/); assert.match(en, /From 7 readings in 2 casts at 1 station, 2024-06-01 to 2024-07-02, down to 20 m\./);
  assert.match(ja, /St &lt;1&gt;の水深別の水温（°C）/); assert.match(ja, /1観測点・2回の観測の測定値7件/);
  assert.equal(en.match(/assistant-ctd-range/g)?.length, 3); assert.equal(en.match(/<polyline/g)?.length, 2); // nothing between 10 and 15 m: the line stops there
  const ys = [...en.matchAll(/<circle [^>]*cy="([\d.]+)"/g)].map(m => Number(m[1])); assert.ok(ys[0] < ys[1] && ys[1] < ys[2]); // the surface is at the top
  assert.match(draw(month, "en"), /<h3>pH by month<\/h3>/); assert.match(draw(month, "ja"), /2024年6月/); assert.equal(draw(month, "en").match(/<polyline/g)?.length, 1);
  assert.ok(!/NaN|Infinity/.test(en + draw({ ...month, groups: month.groups.map(g => ({ ...g, mean: 8, min: 8, max: 8 })) }, "en")));
  // Only with the dataset's name around it, and only whole.
  assert.deepEqual(figures.parseFigures([depth, own({ ...depth, by: "cast" }), own({ ...depth, groups: month.groups }), own({ ...depth, groups: [{ ...depth.groups[0], min: 20 }, depth.groups[1]] }), own({ ...depth, groups: depth.groups.slice(0, 1) }), own({ ...depth, first: "June" })]), []);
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

test("a newer release's charts stay in the chat and are named, not drawn", () => {
  const share = { kind: "share", by: "year", taxon: "Mugil cephalus", columns: [{ key: "2020", samples: 4, detected: 1 }] };
  const list = [{ kind: "heatmap", note: "<b>x</b>" }, share, { kind: "own", dataset: "Mine", figure: { kind: "later" } }, { kind: "extra" }];
  assert.deepEqual(figures.keepFigures(list), list.slice(0, 3)); assert.deepEqual(figures.parseFigures(list), [share]); assert.equal(figures.laterFigures(list), 2);
  // Known kinds that are malformed, and anything the account would refuse, are still dropped.
  for (const bad of [{ kind: "share" }, { kind: "ctd" }, { kind: "Table" }, { rows: [] }, null, { kind: "later", x: "x".repeat(20_001) }, { kind: "own", dataset: "M", figure: { kind: "own", dataset: "M", figure: { kind: "later" } } },
    { kind: "own", dataset: "M", figure: { kind: "sst" } }, { kind: "own", dataset: "M", figure: { kind: "later" }, more: 1 }]) assert.deepEqual(figures.keepFigures([bad]), [], JSON.stringify(bad)?.slice(0, 60));
  const draw = (value: unknown, locale = "en") => renderToStaticMarkup(React.createElement(figureView.AnswerFigures, { figures: figures.parseFigures(value), later: figures.laterFigures(value), locale }));
  assert.match(draw(list), /2 charts that this version of OCEAN can&#x27;t show/); assert.match(draw(list), /ec-/); assert.doesNotMatch(draw(list), /<b>|heatmap/);
  assert.match(draw(list.slice(0, 1)), /^<p class="assistant-figure-note">This answer has a chart .*It stays in the chat/); assert.match(draw(list.slice(0, 1), "ja"), /表示できない図が1点/);
  assert.doesNotMatch(draw([share]), /can&#x27;t show/);
});

test("a save sends the latest messages the account takes, and a refusal isn't a lost connection", async () => {
  const sync = load("chat-sync.ts", { "./answer-figures.ts": figures, "./chat-store": store });
  const chat = { id: "cabc", title: "t", created: 1, updated: 2, archived: false, messages: Array.from({ length: 62 }, (_, i) => ({ role: i % 2 ? "assistant" : "user", text: String(i) })) };
  let sent: any; const answer = (status: number, body: object) => sync.saveChat(async (_: string, init: RequestInit) => { sent = JSON.parse(String(init.body)); return Response.json(body, { status }); }, chat);
  assert.equal((await answer(200, { saved: true, chat })).saved, true); assert.equal(sent.messages.length, store.MAX_MESSAGES); assert.equal(sent.messages.at(-1).text, "61");
  for (const [status, reason] of [[422, "refused"], [413, "refused"], [503, "unavailable"], [500, "unavailable"], [401, "access"]] as const) assert.equal((await answer(status, { error: { code: "x" } })).reason, reason);
});

test("a chat saved in a newer format is not opened by this page, and one without a format is", async () => {
  const sync = load("chat-sync.ts", { "./answer-figures.ts": figures, "./chat-store": store });
  const saved = { id: "cabc", title: "t", created: 1, updated: 2, archived: false, messages: [{ role: "user", text: "hi" }] };
  const open = (chat: object) => sync.getChat(async () => Response.json({ chat }), "cabc");
  assert.equal((await open(saved)).chat.messages[0].text, "hi"); // from an API that doesn't send a format yet
  assert.equal((await open({ ...saved, format: store.CHAT_FORMAT })).ok, true);
  assert.deepEqual(await open({ ...saved, format: store.CHAT_FORMAT + 1 }), { ok: false, reason: "newer_format", status: 200 });
});
