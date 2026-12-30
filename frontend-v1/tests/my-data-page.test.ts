import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";
import * as ednaModel from "../src/edna-model.ts";
import * as myData from "../src/my-data.ts";

const require = createRequire(import.meta.url);
function load(file: string, deps: Record<string, unknown> = {}) {
  const module = { exports: {} as Record<string, any> };
  const code = ts.transpileModule(readFileSync(new URL(`../src/${file}`, import.meta.url), "utf8"), { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX } }).outputText;
  new Function("require", "module", "exports", code)((name: string) => name.endsWith(".css") ? {} : deps[name] ?? require(name), module, module.exports);
  return module.exports;
}
const maps: any[] = [];
const { aroundJapan } = load("catalogue-map.tsx");
const hooks = load("page-hooks.ts", { "./my-data": myData });
const casts = load("my-data-casts.tsx", { "./my-data": myData, "./edna-model": ednaModel, "./page-hooks": hooks });
const loggers = load("my-data-loggers.tsx", { "./my-data": myData, "./edna-model": ednaModel, "./page-hooks": hooks, "./my-data-casts": casts });
const page = load("my-data-page.tsx", { "./my-data-casts": casts, "./my-data-loggers": loggers, "./page-hooks": hooks, "./my-data": myData, "./edna-model": ednaModel, "./catalogue-map": { aroundJapan, CatalogueMap: (props: any) => { maps.push(props); return null; } } });
const render = (component: any, props: object) => renderToStaticMarkup(React.createElement(component, props as any)).replaceAll("&quot;", '"');

test("the check shows where each site is, and says which are not near Japan or have no place", () => {
  const sites = [{ site: "Bay", samples: 3, lat: 38.3, lon: 141.5 }, { site: "Cape", samples: 1, lat: 38.2, lon: -141.4 }, { site: "Pier", samples: 1, lat: null, lon: null }];
  const en = render(page.SiteMap, { sites, locale: "en" }), ja = render(page.SiteMap, { sites, locale: "ja" });
  assert.deepEqual(maps[0].layers.sites.map((s: any) => [s.lat, s.lon, s.count, s.own]), [[38.3, 141.5, 3, true], [38.2, -141.4, 1, true]]);
  assert.match(en, /Not near Japan: Cape \(38\.2, -141\.4\)\./); assert.match(en, /1 site isn.*t on the map/); assert.match(en, /<td>Pier<\/td><td>–<\/td>/);
  assert.match(ja, /日本周辺にない地点：Cape/); assert.match(ja, /1地点は/);
  assert.equal(render(page.SiteMap, { sites: sites.slice(0, 1), locale: "en" }).includes("Not near Japan"), false);
  for (const none of [undefined, [], sites.slice(2)]) assert.equal(render(page.SiteMap, { sites: none, locale: "en" }), "");
});

const cast = { key: "k", cast: "C1", station: "St1", date: "2024-06-01", lat: null, lon: null, depths: 4, max_depth: 10, every: 1, depthsAt: [1, 2, 5, 10],
  measurements: [{ name: "temperature", unit: "°C", values: [18, 17.5, null, 12] }, { name: "salinity", unit: "PSU", values: [null, 33, 33.2, 33.4] }, { name: "ph", unit: "", values: [null, null, null, null] }] };

test("each measurement has its own chart, a gap stays a gap, and the numbers are in a table", () => {
  const en = render(casts.ProfileView, { profile: cast, locale: "en" }), ja = render(casts.ProfileView, { profile: cast, locale: "ja" });
  assert.equal(en.match(/<svg/g)?.length, 2); assert.match(en, /Temperature \(°C\) by depth: 12 to 18, from 1 to 10 m/); assert.match(en, /No values in this cast: pH/);
  assert.match(ja, /水温（°C）の深さ方向の変化/); assert.match(ja, /この観測の数値/);
  const lines = [...en.matchAll(/<polyline points="([^"]+)"/g)].map(m => m[1].split(" ").length);
  assert.deepEqual(lines, [2, 3]); // temperature stops at the gap; its last value is a dot
  // Deeper is lower on the page.
  const ys = [...en.matchAll(/<polyline points="([^"]+)"/g)][1][1].split(" ").map(p => Number(p.split(",")[1])); assert.ok(ys[0] < ys[1] && ys[1] < ys[2]);
  assert.match(render(casts.ProfileView, { profile: { ...cast, every: 3, depths: 6000 }, locale: "en" }), /6,000 rows: one in 3/);
});

test("scales have round steps that hold every value, also when all are the same or negative", () => {
  for (const [low, high] of [[12, 18], [33.1, 33.4], [0, 46], [5, 5], [0, 0], [-0.05, 0.02], [1022.3, 1025]]) {
    const found = casts.ticks(low, high, 3); assert.ok(found.length >= 2 && found.length <= 6, String(found)); assert.ok(found[0] <= low && found.at(-1) >= high, `${low}–${high}: ${found}`);
  }
});

test("units the file doesn't state are asked for, and only shown once saved", () => {
  const rows = [{ name: "temperature", column: "temp_c", unit: "°C", stated: true, values: 3 }, { name: "oxygen", column: "DO", unit: null, stated: false, values: 3, options: ["mg/L", "%"] }, { name: "ph", column: "pH", unit: "", stated: true, values: 3 }];
  const asked = render(page.UnitTable, { rows, locale: "en", busy: false, onUnit: () => undefined });
  assert.equal(asked.match(/<select/g)?.length, 1); assert.match(asked, /Unit of DO/); assert.match(asked, /1 column/); assert.doesNotMatch(asked, /pH/);
  assert.match(render(page.UnitTable, { rows, locale: "ja", busy: false, onUnit: () => undefined }), /1列の単位/);
  assert.doesNotMatch(render(page.UnitTable, { rows: [{ ...rows[1], unit: "mg/L" }], locale: "en", busy: false }), /<select/);
  assert.equal(render(page.UnitTable, { rows: undefined, locale: "en", busy: false }), "");
});

test("a CTD check counts casts and stations and leaves the units to their table", () => {
  const report = { ok: false, summary: { casts: 2, stations: 1, depths: 9, max_depth: 10, first: "2024-06-01", last: "2024-06-02", with_coordinates: 0, measurements: [] }, problems: [{ code: "needs_unit", level: "error", file: "profiles", column: "DO", count: 1, examples: [] }] };
  const en = render(page.Check, { report, locale: "en" }); assert.match(en, /Casts<\/dt><dd>2/); assert.doesNotMatch(en, /Choose the unit|Samples|No problems/);
  assert.match(render(page.Check, { report, locale: "ja" }), /観測回数/);
});

test("the chat switch says what is sent for each type of dataset", () => {
  const draw = (kind: string, chat: boolean, locale: string) => render(page.ChatUse, { data: { kind, chat, name: "Mine" }, locale, busy: false, failure: null, onChange: () => undefined, onAsk: () => undefined });
  const ctd = draw("ctd", false, "en"), edna = draw("edna", false, "en");
  assert.match(ctd, /Allow in Ask OCEAN/); assert.match(ctd, /stations and cast names, dates, coordinates, depths, measurements with their units/); assert.match(ctd, /“Measured by” and your notes aren.*t sent/); assert.doesNotMatch(ctd, /species/);
  assert.match(edna, /species and read counts/); assert.doesNotMatch(edna, /casts?\b/);
  const logger = draw("logger", false, "en");
  assert.match(logger, /daily or monthly temperatures with the number of readings/); assert.match(logger, /only daily or monthly values are sent: mean, lowest and highest\. With one reading a day, these are your readings\. “Measured by” and your notes aren.*t sent/); assert.doesNotMatch(logger, /species|casts?\b/); assert.match(draw("logger", false, "ja"), /記録が1日1回の場合は、記録そのものと同じ値になります。「観測者・機関」とメモは送信されません/);
  assert.match(draw("ctd", true, "ja"), /使用をやめる/); assert.match(draw("ctd", false, "ja"), /測定値とその単位.*「観測者・機関」とメモは送信されません/);
});

const days = { date: ["2024-06-01", "2024-06-02", "2024-06-05"], readings: [24, 24, 3], mean: [16, 16.5, 17], min: [15, 15.5, 16.8], max: [17, 18, 17.2] };
const logger = { key: "k", site: "Bay", logger: "L1", depths: [2, 2], readings: 51, interval: 3600, first: "2024-06-01", last: "2024-06-05", mean: 16.3, min: 15, max: 18 };

test("a logger's days are drawn with their range, a missing day is a gap, and the numbers are in a table", () => {
  const view = (locale: string, more = {}) => render(loggers.LoggerView, { data: { loggers: [logger], zone: "UTC+09:00", chosen: logger, days: 3, daily: days, ...more }, locale });
  const en = view("en"), ja = view("ja");
  assert.match(en, /aria-label="Daily water temperature at Bay · L1 · 2 m, 2024-06-01 to 2024-06-05: 15\.0 to 18\.0 °C"/); assert.match(ja, /日ごとの水温/);
  assert.equal(en.match(/<polyline/g)?.length, 1); assert.equal(en.match(/<polygon/g)?.length, 1); assert.equal(en.match(/md-range-one/g)?.length, 1);
  assert.match(en, /Days are counted in UTC\+09:00/); assert.match(en, /<details><summary>Numbers of each day/); assert.match(ja, /日ごとの数値/); assert.doesNotMatch(en, /days are shown/);
  assert.match(view("en", { days: 5000 }), /The last 3 of 5,000 days are shown/);
  // A logger that records every third day has no gaps for that.
  assert.equal(render(loggers.DailyChart, { daily: days, name: "Bay", step: 5, locale: "en" }).match(/md-range-one/g), null);
  assert.doesNotMatch(render(loggers.DailyChart, { daily: { date: ["2024-06-01"], readings: [1], mean: [16], min: [16], max: [16] }, name: "Bay", locale: "en" }), /NaN/);
});

test("the site of a file without one is asked for, and stays a choice", () => {
  const report = (read: object) => ({ ok: false, problems: [], summary: {}, columns: { temperatures: { names: ["time", "temp", "place"], fields: ["site", "time"], read, made: { field: "site", value: "=Mock Bay", example: null } } } });
  const ask = (read: object, locale = "en") => render(loggers.SiteName, { report: report(read), locale, busy: false, onColumns() {} });
  assert.match(ask({}), /Site name for the whole file/); assert.match(ask({}), /aria-invalid="true"/); assert.match(ask({}, "ja"), /ファイル全体の地点名/);
  assert.match(ask({ site: "=Mock Bay" }), /value="Mock Bay"/); assert.equal(ask({ site: "place" }), "");
  assert.equal(render(loggers.SiteName, { report: { ok: false, problems: [], summary: {} }, locale: "en", busy: false, onColumns() {} }), "");
  const table = render(page.ColumnTable, { report: report({ site: "=Mock Bay" }), locale: "en", busy: false, onColumns() {} });
  assert.match(table, /<option value="=Mock Bay" selected="">Whole file: Mock Bay/); assert.match(table, /Date and time<small> \(time\)/);
});

test("a logger check counts loggers and readings, and says in which time zone days are counted", () => {
  const report = { ok: true, problems: [], summary: { readings: 1536, sites: 2, loggers: 2, with_coordinates: 2, first: "2024-06-01", last: "2024-07-02", interval: [600, 3600], zone: "UTC+09:00", mean: 17.8, min: 14, max: 21 } };
  const en = render(page.Check, { report, locale: "en" }), ja = render(page.Check, { report, locale: "ja" });
  assert.match(en, /Loggers<\/dt><dd>2/); assert.match(en, /10 min – 1 h/); assert.match(en, /14 – 21 °C/); assert.match(en, /Days are counted in UTC\+09:00/); assert.match(ja, /10分 – 1時間/); assert.match(ja, /ロガー<\/dt><dd>2/);
  assert.deepEqual([1, 90, 86400, 172800].map(s => loggers.every(s, "en")), ["1 s", "90 s", "1 day", "2 days"]);
});

test("notes that change what the numbers mean are seen without opening anything", () => {
  const note = (code: string, to?: string) => ({ code, level: "note", file: "temperatures", count: 1, examples: [], ...(to ? { to } : {}) });
  const report = { ok: true, summary: {}, problems: [note("dates_read_as", "day/month/year"), note("converted_fahrenheit"), note("zone_from_name", "UTC"), note("site_for_all", "Bay")] };
  const [open, closed] = render(page.Check, { report, locale: "en" }).split("<details");
  assert.match(open, /Dates were read as day\/month\/year\. Check the first and last date/); assert.match(open, /converted from °F to °C/); assert.match(open, /time zone the column name states: UTC/);
  assert.doesNotMatch(closed, /converted|Dates were|time zone/); assert.match(closed, /site you named: Bay/);
  const ja = render(page.Check, { report: { ...report, problems: [note("dates_read_as", "month/day/year, day/month/year"), note("converted_fahrenheit")] }, locale: "ja" });
  assert.match(ja, /月\/日\/年と日\/月\/年/); assert.match(ja, /°Fから°Cに換算/); assert.doesNotMatch(ja, /<details/);
});

test("with several temperature columns the choice of one is open", () => {
  const report = { ok: false, summary: {}, problems: [{ code: "which_temperature", level: "error", file: "temperatures", count: 2, to: "“Air”, “Water”", examples: [] }], columns: { temperatures: { names: ["time", "Air", "Water"], fields: ["time", "temperature"], read: { time: "time" } } } };
  assert.match(render(page.Check, { report, locale: "en" }), /2 temperature columns: “Air”, “Water”\. Choose the one with the water temperature/);
  const table = render(page.ColumnTable, { report, locale: "en", busy: false, onColumns() {} });
  assert.match(table, /<details[^>]* open=""/); assert.match(table, /class="is-open"><option value="" selected="">Choose a column/);
});

test("the order of dates is asked for where the file leaves it open", () => {
  const orders = { options: ["month/day/year", "day/month/year"], read: null as string | null }, columns = { names: ["time"], fields: ["time"], read: { time: "time" }, orders };
  const report = { ok: false, summary: {}, problems: [{ code: "date_order", level: "error", file: "temperatures", count: 1, examples: [] }], columns: { temperatures: columns } };
  const show = (locale: string, read: string | null) => render(loggers.DateOrder, { report: { ...report, columns: { temperatures: { ...columns, orders: { ...orders, read } } } }, locale, busy: false, onColumns() {} });
  assert.match(render(page.Check, { report, locale: "en" }), /Choose the order below/);
  assert.match(show("en", null), /aria-invalid="true".*Choose an order.*month\/day\/year.*day\/month\/year/); assert.match(show("ja", null), /ファイルの日付の順序.*月\/日\/年/);
  assert.match(show("en", "day/month/year"), /<option value="day\/month\/year" selected="">/); assert.doesNotMatch(show("en", "day/month/year"), /Choose an order|is-open/);
  assert.equal(render(loggers.DateOrder, { report: { ...report, columns: { temperatures: { ...columns, orders: undefined } } }, locale: "en", busy: false, onColumns() {} }), "");
});

test("depths taken as one logger are said openly", () => {
  const report = { ok: true, summary: {}, problems: [{ code: "depths_joined", level: "note", file: "temperatures", count: 1, examples: [{ row: 2, value: "Bay, 1–4 m" }] }] };
  const html = render(page.Check, { report, locale: "en" }); assert.match(html, /taken as one logger.*Bay, 1–4 m/); assert.doesNotMatch(html, /<details/);
  assert.match(render(page.Check, { report, locale: "ja" }), /1台のロガーのものとしました/);
});

test("°F can be chosen for a logger, and a day with few readings is marked", () => {
  const rows = [{ name: "temperature", column: "temp", unit: "°F", values: 3, stated: false, options: ["°C", "°F"] }], unit = render(page.UnitTable, { rows, locale: "en", busy: false, onUnit() {} });
  assert.match(unit, /<option value="°F" selected="">/); assert.match(unit, /Values in °F are converted to °C/); assert.doesNotMatch(unit, /never converted/);
  assert.match(render(page.UnitTable, { rows: [{ ...rows[0], unit: "°C", options: ["°C"] }], locale: "en", busy: false, onUnit() {} }), /never converted/);
  const view = render(loggers.LoggerView, { data: { loggers: [logger], zone: "UTC", chosen: logger, days: 3, daily: days }, locale: "en" });
  assert.equal(view.match(/class="is-part"/g)?.length, 1); assert.match(view, /1 day has fewer than half of the usual readings/);
});

test("columns can be chosen: open while one is missing, with every column of the file to pick from", () => {
  const report = { ok: false, summary: {}, problems: [{ code: "missing_column", level: "error", file: "samples", column: "site", count: 1, examples: [] }],
    columns: { samples: { names: ["code", "spot"], fields: ["sample_id", "site", "lat"], read: { sample_id: "code" } } } };
  const en = render(page.ColumnTable, { report, locale: "en", busy: false, onColumns() {} }), ja = render(page.ColumnTable, { report, locale: "ja", busy: false, onColumns() {} });
  assert.match(en, /<details class="md-columns" open/); assert.equal(en.match(/<select/g)?.length, 3); assert.match(en, /Sample ID<small> \(sample_id\)<\/small><\/td>/); assert.match(en, /Site<small> needed<\/small>/); assert.match(en, /Choose a column/);
  assert.match(en, /<option value="code" selected="">code/); assert.equal(en.match(/class="is-open"/g)?.length, 1); assert.doesNotMatch(en, /Undo/);
  assert.match(ja, /地点/); assert.match(ja, /このファイルにはない/); assert.match(ja, /（必須）/);
  const fine = render(page.ColumnTable, { report: { ...report, problems: [] }, chosen: ["samples"], locale: "en", busy: false, onColumns() {} });
  assert.doesNotMatch(fine, /<details[^>]* open/); assert.match(fine, /Undo my choices<span class="md-sr"> Samples/);
  for (const columns of [undefined, {}]) assert.equal(render(page.ColumnTable, { report: { ...report, columns }, locale: "en", busy: false, onColumns() {} }), "");
});

test("a station or cast the file lacks is offered with an example, and stays a choice in the table", () => {
  const report = (field: string, value: string, example: [string, string] | null, read = {}) => ({ ok: false, summary: {}, problems: [], columns: { profiles: { names: ["label"], fields: ["cast_id", "station"], read, made: { field, value, example } } } });
  const draw = (r: object, locale = "en") => render(page.MadeColumn, { report: r, locale, busy: false, onColumns() {} });
  const station = report("station", "=cast_id", ["2024-01-O-s1", "O-s1"]);
  assert.match(draw(station), /“2024-01-O-s1” gives “O-s1”/); assert.match(draw(station), /Take it from the cast ID/); assert.match(draw(station, "ja"), /「2024-01-O-s1」→「O-s1」/);
  assert.match(draw(report("cast_id", "=station+date", ["Bay, 2024-06-01", "Bay 2024-06-01"])), /Two casts at a station on the same day would become one/);
  const chosen = report("station", "=cast_id", ["2024-01-O-s1", "O-s1"], { station: "=cast_id" });
  assert.equal(draw(chosen), ""); assert.equal(draw(report("station", "=cast_id", null)), ""); assert.equal(draw({ ok: true, summary: {}, problems: [] }), "");
  assert.match(render(page.ColumnTable, { report: chosen, locale: "en", busy: false, onColumns() {} }), /<option value="=cast_id" selected="">Taken from the cast ID/);
});

test("a sheet can be chosen only when a workbook has several", () => {
  const draw = (sheets: object | undefined, locale = "en") => render(page.SheetChoice, { report: { ok: false, summary: {}, problems: [], sheets }, locale, busy: false, onColumns() {} });
  const open = draw({ samples: { names: ["Water", "Fish"], read: null } });
  assert.match(open, /Excel sheet for Samples/); assert.match(open, /<option value="" selected="">Choose a sheet/); assert.match(open, /class="is-open"/); assert.equal(open.match(/<option/g)?.length, 3);
  const read = draw({ samples: { names: ["Water", "Fish"], read: "Fish" } }, "ja");
  assert.match(read, /<option value="Fish" selected="">/); assert.doesNotMatch(read, /シートを選択|is-open/); assert.match(read, /Excelシート/);
  assert.equal(draw(undefined), ""); assert.equal(draw({}), "");
});

test("a folder is offered beside the two files, and what was read is told", () => {
  const row = (replaces: boolean, locale = "en") => render(page.FolderRow, { locale, working: false, disabled: false, replaces, onChange() {} });
  assert.match(row(false), /type="file"[^>]*webkitdirectory|webkitdirectory[^>]*type="file"/); assert.doesNotMatch(row(false), /replaces/);
  assert.match(row(true), /replaces the ones above/); assert.match(row(true, "ja"), /配列ファイルは送信されません/);
  assert.equal(myData.folderText({ samples: 1, without_file: 0 }, "en"), "1 sample was read from the ANEMONE folder.");
  assert.match(myData.folderText({ samples: 1200, without_file: 2 }, "en"), /^1,200 samples were read .* 2 have no species file/); assert.match(myData.folderText({ samples: 3, without_file: 1 }, "ja"), /1試料には種のファイル/);
});

test("the list mentions space and drafts only when they matter", () => {
  const state = (datasets: number, bytes: number, ...status: string[]) => ({ usage: { datasets, bytes }, limits: { datasets: 20, bytes: 50 * 1024 * 1024, draft_days: 7 }, datasets: status.map(s => ({ status: s })) });
  const usage = (value: object, locale = "en") => render(page.Usage, { state: value, locale });
  assert.equal(usage(state(2, 2_000, "ready", "off")), "");
  assert.match(usage(state(2, 2_000, "ready", "draft")), />Drafts are deleted after 7 days without changes\.</);
  assert.match(usage(state(16, 2_000, "ready")), />16 of 20 datasets, [^.]+ of 50\.0 MB used\.</);
  assert.match(usage(state(2, 45 * 1024 * 1024, "draft"), "ja"), /容量 .*下書きは7日間/);
});

test("the satellite source is chosen from a list and named with the result", () => {
  const show = (satellite: unknown, locale: "en" | "ja" = "en") => render(page.SatelliteUse, { data: { id: "a", version: 1, satellite }, locale, client: {}, lost() {}, onChange() {} });
  const first = show(null);
  assert.match(first, /<option value="mur" selected="">MUR \(about 1 km, from June 2002\)/); assert.match(first, /NOAA Geo-Polar Blended/); assert.match(first, /NOAA OISST/);
  assert.match(first, /public servers of NOAA or NASA in the United States/); assert.match(show(null, "ja"), /NOAAまたはNASAの公開サーバー/);
  const done = show({ source: "oisst", total: 3, done: 3, found: 1, later: 1 });
  assert.match(done, /1 of 3 samples with coordinates, from NOAA OISST\./); assert.match(done, /about 25 km, or no data for that day/); assert.match(done, /value="oisst" selected/);
  assert.match(show({ source: "blended", total: 3, done: 3, found: 3, later: 0 }, "ja"), /NOAA Geo-Polar Blended）/);
  assert.match(show({ total: 3, done: 3, found: 3, later: 0 }), /from MUR\./); // looked up before there was a choice
});

test("the same file in another dataset is pointed out, with a link to it", () => {
  const others = [{ role: "samples", id: "a".repeat(32), name: "Bay <1>" }, { role: "samples", id: "b".repeat(32), name: "Bay 2" }];
  const en = render(page.AlsoIn, { others, role: "samples", locale: "en", go() {} });
  assert.match(en, /The same file is also in /); assert.match(en, new RegExp("dataset=" + "a".repeat(32))); assert.match(en, /Bay &lt;1&gt;/); assert.match(en, /Bay 2/);
  assert.match(render(page.AlsoIn, { others, role: "samples", locale: "ja", go() {} }), /同じファイル/);
  for (const none of [undefined, []]) assert.equal(render(page.AlsoIn, { others: none, role: "samples", locale: "en", go() {} }), "");
  assert.equal(render(page.AlsoIn, { others, role: "detections", locale: "en", go() {} }), "");
});

test("the catalogue lists only the person's datasets in use, marked as not reviewed", () => {
  const row = (id: string, name: string, status: string) => ({ id: id.repeat(32), name, kind: "edna", status, summary: { samples: 3, sites: 1 }, updated: "2026-12-28T00:00:00Z" });
  const rows = [row("a", "In use", "ready"), row("b", "Unfinished", "draft"), row("c", "Switched off", "off")];
  const en = render(page.MyDatasetList, { rows, locale: "en" });
  assert.match(en, /In use/); assert.match(en, /3 samples/); assert.match(en, /Added by you, not reviewed\. Only you can see it\./); assert.doesNotMatch(en, /Unfinished|Switched off/);
  assert.match(render(page.MyDatasetList, { rows, locale: "ja" }), /未レビュー/);
  assert.equal(render(page.MyDatasetList, { rows: rows.slice(1), locale: "en" }), "");
});

test("columns read as species can be unticked, also in a table too wide for the other choices", () => {
  const species = { names: ["Mugil cephalus", "DNA_ng_ul"], left_out: ["DNA_ng_ul"], more: 1200 };
  const report = (more = {}, problems: object[] = []) => ({ ok: true, summary: {}, problems, columns: { detections: { names: [], fields: [], read: {}, species: { ...species, ...more } } } });
  const draw = (r: object, locale = "en", chosen?: string[]) => render(page.ColumnTable, { report: r, chosen, locale, busy: false, onColumns() {} });
  const en = draw(report(), "en", ["detections"]);
  assert.match(en, /Untick those that aren.*t/); assert.match(en, /<input type="checkbox" checked=""\/> Mugil cephalus/); assert.match(en, /<input type="checkbox"\/> DNA_ng_ul/);
  assert.match(en, /1,200 more aren.*t listed/); assert.match(en, /Undo my choices/); assert.doesNotMatch(en, /<select|<details[^>]* open/); assert.match(draw(report({ more: 0 }), "ja"), /チェックを外してください/);
  assert.match(draw(report({}, [{ code: "maybe_not_species", level: "warning", file: "detections", column: "DNA_ng_ul", count: 1, examples: [] }])), /<details[^>]* open/);
});

test("what was read from times, units and depths is said in both languages", () => {
  const say = (code: string, file: string, more = {}) => ["en", "ja"].map(locale => myData.problemText({ code, level: "warning", file, count: 2, examples: [], ...more } as any, locale as "en"));
  assert.match(say("zone_in_times", "samples", { to: "UTC+09:00" })[0], /UTC\+09:00.*counted in UTC/); assert.match(say("zone_in_times", "profiles", { to: "UTC+09:00" })[0], /Days are counted in it/);
  assert.match(say("few_dates_settle", "temperatures", { to: "day/month/year" })[1], /2件.*日\/月\/年/); assert.match(say("maybe_fahrenheit", "temperatures", { column: "T_F" })[0], /“T_F” may mean °F/);
  for (const code of ["not_species", "no_species_left", "unit_line", "remark_like_row", "another_zone", "column_left_out", "above_surface", "station_like_time", "cast_over_midnight"]) for (const text of say(code, "profiles")) assert.doesNotMatch(text, /needs a look|確認が必要な点/);
  const report = { ok: true, summary: {}, problems: [{ code: "zone_in_times", level: "note", file: "profiles", to: "UTC+09:00", count: 1, examples: [] }] };
  assert.doesNotMatch(render(page.Check, { report, locale: "en" }), /<details/);
});
