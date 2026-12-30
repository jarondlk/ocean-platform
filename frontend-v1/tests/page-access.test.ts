import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";

const require = createRequire(import.meta.url), src = new URL("../src/", import.meta.url), loaded = new Map<string, any>();
function load(name: string): any {
  const file = [name, `${name}.ts`, `${name}.tsx`].find(f => /\.tsx?$/.test(f) && existsSync(new URL(f, src)))!;
  if (loaded.has(file)) return loaded.get(file);
  const module = { exports: {} as Record<string, any> };
  loaded.set(file, module.exports);
  const code = ts.transpileModule(readFileSync(new URL(file, src), "utf8"), { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX } }).outputText;
  new Function("require", "module", "exports", code)((id: string) => id.endsWith(".css") ? {} : id.endsWith(".json") ? { __esModule: true, default: JSON.parse(css(id)) } : id.startsWith("./") ? load(id.slice(2)) : require(id), module, module.exports);
  return module.exports;
}
const render = (component: any, props: object) => renderToStaticMarkup(React.createElement(component, props as any)).replaceAll("&quot;", '"').replaceAll("&#x27;", "'");
const css = (file: string) => readFileSync(new URL(file, src), "utf8");

test("only a change that gives or takes away control is confirmed first, and its button names the person", () => {
  const { needsConfirming, PersonRow } = load("people-admin");
  assert.deepEqual([{ role: "admin" }, { status: "suspended" }, { role: "researcher" }, { status: "active" }].map(needsConfirming), [true, true, false, false]);
  const user = { id: "u1", email: "person@example.org", display_name: null, role: "researcher", status: "active", last_login_at: null };
  const row = (over: object) => render(PersonRow, { user: { ...user, ...over }, locale: "en", self: false, lastAdmin: false, onChange: async () => undefined });
  assert.match(row({}), /Suspend<span class="pa-sr"> person@example\.org/); assert.match(row({ status: "suspended" }), /Reactivate<span class="pa-sr"> person@example\.org/);
});

test("a choice within a catalogue page keeps the page, and another site, station or list is a new one", () => {
  const { pageOf } = load("context-catalog"), station = { kind: "ctd-station", id: "A", cast: null, measure: null, beside: null, besideCast: null };
  assert.equal(pageOf(station), pageOf({ ...station, cast: "c2", measure: "salinity" }));
  assert.equal(new Set([station, { ...station, id: "B" }, { kind: "ctd-stations" }, { kind: "site", id: "A" }, { kind: "site", id: "B" }].map(pageOf)).size, 5);
});

test("the ends of a time axis are days, months or years, whichever tell them apart", () => {
  const { axisEnds } = load("edna-model"), ends = (a: string, b: string, locale = "en") => axisEnds(Date.parse(a), Date.parse(b), locale);
  assert.deepEqual(ends("2022-01-15", "2022-12-15"), ["Jan 2022", "Dec 2022"]); assert.deepEqual(ends("2022-01-15", "2022-12-15", "ja"), ["2022年1月", "2022年12月"]);
  assert.deepEqual(ends("2022-06-01", "2022-06-20"), ["1 Jun 2022", "20 Jun 2022"]); assert.deepEqual(ends("2022-06-01", "2022-06-01"), ["1 Jun 2022"]);
  assert.deepEqual(ends("2017-06-01", "2023-06-01"), ["2017", "2023"]);
});

test("a density keeps the decimals that tell water masses apart, everywhere it is shown", () => {
  const density = { id: "density", unit: "g/cm³" }, model = load("ctd-model"), figures = load("answer-figures");
  assert.equal(model.withUnit(1.0251234, density, "en"), "1.025123 g/cm³"); assert.equal(model.withUnit(25.12345, { id: "sigma_t", unit: "kg/m³" }, "en"), "25.123 kg/m³");
  assert.equal(figures.ctdValue(1.0251234, "g/cm³"), "1.025123 g/cm³"); assert.equal(figures.ctdValue(12.34567, "°C"), "12.346 °C");
  const chart = render(load("my-data-casts").ProfileChart, { name: "density", unit: "g/cm³", depths: [1, 5], values: [1.024512, 1.025124], at: 0, onAt() {}, locale: "en" });
  assert.match(chart, /1\.024512 · 1 m/); assert.match(chart, />1\.0245</);
});

test("charts give their numbers without a mouse", () => {
  const charts = load("edna-charts"), title = "Water temperature";
  const line = render(charts.TemperatureChart, { points: [{ date: "2022-01-15", label: "Jan 2022", water: null, sst: 8.1 }, { date: "2022-12-15", label: "Dec 2022", water: null, sst: 14.2 }], title, locale: "en" });
  assert.match(line, /<summary>Numbers<\/summary>/); assert.match(line, /<th scope="row">Jan 2022<\/th><td class="num">8\.1</); assert.doesNotMatch(line, /Water \(°C\)/);
  assert.match(line, />Jan 2022<\/text>/); assert.match(line, />Dec 2022<\/text>/);
  const pairs = render(charts.PairColumns, { columns: [{ key: "1", label: "Jan", a: 0.5, b: null }], names: ["A", "B"], title, format: (v: number | null) => v === null ? "—" : `${v * 100}%`, locale: "ja" });
  assert.match(pairs, /数値/); assert.match(pairs, /<td class="num">50%/); assert.match(pairs, /class="ec-pairs" role="img" tabindex="0" aria-label="Water temperature"/);
  const { head, rows } = load("catalogue-home").monthTable([{ family: "ctd", datasets: [{ months: [["2024-01", 2]] }, { months: [["2024-01", 1], ["2024-02", 4]] }] }, { family: "sst", datasets: [{ months: [] }] }], "en");
  assert.equal(head.length, 2); assert.deepEqual(rows.map((r: string[]) => r[1]), ["3", "4"]);
});

test("a list says how many rows a search leaves, and a wide table can be scrolled by key", () => {
  const { SearchBox, Wide } = load("edna-pages"), box = (found: number, locale: string) => render(SearchBox, { value: "x", onChange() {}, label: "Search", found, locale });
  assert.match(box(3, "en"), /role="status">3 in the list</); assert.match(box(0, "en"), /role="status">Nothing found</); assert.match(box(0, "ja"), /見つかりませんでした/);
  assert.match(render(Wide, { label: "Sites" }), /tabindex="0" role="region" aria-label="Sites"/);
});

test("a check is told in one sentence", () => {
  const { checkNews } = load("my-data-page"), problem = { level: "error", file: "samples", column: null, count: 1, examples: [] };
  const news = (ok: boolean, codes: string[], units: (string | null)[] = [], locale = "en") => checkNews({ ok, summary: { measurements: units.map((unit, i) => ({ name: `m${i}`, unit })) }, problems: codes.map(code => ({ ...problem, code })) }, locale);
  assert.equal(news(true, []), "Check finished: no problems found."); assert.equal(news(false, ["bad_date", "future_date"]), "Check finished: 2 problems.");
  assert.equal(news(false, ["needs_unit"], [null, "PSU"]), "Check finished: 1 unit to choose."); assert.equal(news(false, ["missing_file"]), "Check finished.");
  assert.equal(news(false, ["bad_date"], [null], "ja"), "確認が完了しました：問題1件、単位の選択1件。");
});

test("a missing time zone leads to its list", () => {
  const { Check } = load("my-data-page"), report = { ok: false, summary: {}, problems: [{ code: "needs_time_zone", level: "error", file: "samples", column: null, count: 1, examples: [] }] };
  assert.match(render(Check, { report, zone: "md-zone", locale: "en" }), /<button type="button" class="md-link">Choose the time zone/);
  // A saved dataset has no list to choose from: its file is replaced with itself.
  const saved = render(Check, { report, locale: "en" }), ja = render(Check, { report, locale: "ja" });
  assert.match(saved, /Replace file.*same file again.*Use the new files/); assert.doesNotMatch(saved, /md-link/); assert.match(ja, /差し替え.*同じファイル.*新しいファイルを使う/);
});

test("links in running text are marked by more than their place, and small windows scroll the chat as one", () => {
  const rule = css("../app/globals.css").match(/:is\(([^)]*)\) a \{ color: var\(--blue-ink\); text-decoration: underline; \}/)?.[1] ?? "";
  for (const place of [".md", ".runtime-account-details", ".ep-limits", ".release-meta", ".ep-note", ".md-also", ".ch-footnote"]) assert.ok(rule.split(", ").includes(place), place);
  assert.match(css("assistant-chat.css"), /@media \(max-height: 560px\) \{\s+\.assistant \{ overflow-y: auto; \}/);
});

test("a person's loggers are shown on their own site, with the reason and the days sampled", () => {
  const { OwnLoggers } = load("edna-own"), day = { date: "2024-06-01", readings: 24, mean: 16, min: 15.4, max: 16.6 };
  const one = { dataset: "a".repeat(32), dataset_name: "Loggers", site: "Bay", logger: "L1", depths: [2, 2], by: "name", km: 0.02, days: [day] };
  const page = { own: true, temperature: [{ date: "2024-06-01", water_temp_c: 16.2 }], loggers: [one, { ...one, site: "Pier", by: "distance", km: 0.56, days: [] }], loggers_not_shown: 1 };
  const en = render(OwnLoggers, { page, locale: "en" }), ja = render(OwnLoggers, { page, locale: "ja" });
  assert.match(en, /same site name, less than 0\.1 km away/); assert.match(en, /0\.6 km from this site/); assert.match(en, /16\.0<\/td><td class="num">15\.4 – 16\.6<\/td><td class="num">24<\/td><td class="num">16\.2/);
  assert.match(en, /Days are counted in UTC here/); assert.match(en, /no readings on your sampling days/); assert.match(en, /More of your loggers/);
  assert.match(ja, /この地点の自分の水温ロガー/); assert.match(ja, /地点名が同じ・距離0\.1 km未満/); assert.match(ja, /採水日の記録はありません/);
  for (const none of [{ ...page, own: undefined }, { ...page, loggers: [] }, { own: true, temperature: [] }]) assert.equal(render(OwnLoggers, { page: none, locale: "en" }), "");
});

test("the timeline says when the CTD station pages go on longer than the catalogue's dataset", () => {
  const { LaterCasts } = load("catalogue-home"), summary = JSON.parse(readFileSync(new URL("../../catalogue_sources/catalogue_summary.json", import.meta.url), "utf8"));
  const note = (last: string | null, locale = "en", of = summary) => render(LaterCasts, { summary: of, last, locale, go() {} });
  assert.match(note("2026-11-17"), /href="\/\?view=catalogue&amp;ctd=stations">CTD stations<\/a> and Ask OCEAN have casts up to 17 Nov 2026\./);
  assert.match(note("2026-11-17", "ja"), /2026年11月17日までの観測/);
  for (const last of [null, "2026-03-02", "2025-12-01"]) assert.equal(note(last), "");
  assert.equal(note("2026-11-17", "en", { ...summary, datasets: [] }), "");
});
