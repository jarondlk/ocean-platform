/** The Context Catalog's pages, opened by address as a person does, over invented API replies. */
import assert from "node:assert/strict";
import test from "node:test";
import { api, browser, load, maps, open } from "./draw.ts";

const { ContextCatalog } = load("context-catalog"), { createCatalogueClient } = load("catalogue-service"), { createMyDataClient } = load("my-data");
const MINE = "a".repeat(32), KEY = "b".repeat(16), OWN = `my:${MINE}:${KEY}`;
const source = { name: "Invented survey", url: "https://example.org/survey", id: "invented" };

/** Opens an address with these catalogue and My data replies. */
async function visit(search: string, replies: Record<string, unknown>, options: { mine?: Record<string, unknown>; shown?: boolean; props?: object; locale?: string } = {}) {
  const place = browser(search), catalogue = api(replies), own = api(options.mine ?? {});
  if (options.shown) localStorage.setItem("ocean:show-my-data", "1");
  const props = { client: createCatalogueClient({ fetcher: catalogue.fetcher }), mine: options.mine && createMyDataClient(own.fetcher), locale: options.locale ?? "en", ...options.props };
  const page = await open(ContextCatalog, props);
  return { page, place, asked: catalogue.asked, japanese: () => page.update({ ...props, locale: "ja" }) };
}

const dataset = (over: object) => ({ snapshot_id: "s1", id: "ds-1", family: "edna_metabarcoding", title: { en: "Bay survey", ja: "湾の調査" }, collection: null, project: "P1", tables: { samples: 12, detections: null },
  period: { start: "2023-01", end: "2023-04" }, months: [["2023-01", 4], ["2023-04", 8]], review: "not_reviewed", availability: "available", samples: { total: 12, controls: 2 }, runs: ["RUN7"], sites: [[38.3, 141.5, 10]], ...over });
const summary = { schema_version: "ocean-catalogue-summary-v1", access_revision: "r1", snapshots: [{ snapshot_id: "s1", label: null }], sites: [[38.3, 141.5, "P1", 10]],
  datasets: [dataset({}), dataset({ id: "ctd-1", family: "ctd", title: { en: "Bay casts", ja: "湾のCTD" }, project: null, tables: { casts: 3, depth_observations: 1200 }, runs: undefined, samples: undefined, sites: undefined })] };
const register = { schema_version: "ocean-source-register-v1", built: "2026-12-01", assistant_data: { set_sha256: "c".repeat(64), count: 7, bytes: 10 }, entries: [
  { id: "invented", title: { en: "Invented survey record", ja: "架空の調査の記録" }, match: { source_family: "edna_metabarcoding" }, assistant_source: "edna", same_origin: ["other"], made_by: { en: "A test", ja: "テスト" }, original_source: { name: { en: "Archive", ja: "保管庫" }, url: "https://example.org/a" },
    how_obtained: null, licence: null, citation: null, processing: [{ en: "Controls marked", ja: "対照に印" }], limits: [{ en: "No fish counts", ja: "魚の数は不明" }], reviewed: null, files: { count: 1234, bytes: 2048, set_sha256: "d".repeat(64), basis: { en: "All files", ja: "全ファイル" }, checked: { en: "Yes", ja: "はい" } } },
  { id: "other", title: { en: "Other copy", ja: "別の複製" }, match: null, same_origin: [], made_by: null, original_source: { name: { en: "Archive", ja: "保管庫" }, url: null }, how_obtained: null, licence: null, citation: null, processing: [], limits: [], reviewed: { on: "2026-12-01", by: "Tester" }, files: null }] };
const home = { "/catalogue/summary": summary, "/catalogue/sources": register };

test("the catalogue's first page lists the datasets, and one opens on its own page", async () => {
  const { page, place, japanese } = await visit("?view=catalogue", home);
  assert.equal(page.text("h1"), "Context Catalog"); assert.match(page.html(), /Bay casts/);
  await japanese(); assert.equal(page.text("h1"), "コンテキストカタログ"); assert.match(page.html(), /湾のCTD/);
  const [name] = page.links().find(([, url]) => url.includes("dataset=ctd-1"))!;
  await page.click(name.trim()); assert.match(place.search, /dataset=ctd-1/); assert.match(place.search, /snapshot=s1/); assert.equal(page.text("h1"), "湾のCTD");
});

test("a dataset's page says what, when and where, and shows its source", async () => {
  const { page, place, japanese } = await visit("?view=catalogue&dataset=ds-1&snapshot=s1", home);
  assert.match(page.text("h1"), /RUN7/); assert.match(page.html(), /10 samples \+ 2 controls/); assert.match(page.html(), /Jan 2023 – Apr 2023/); assert.match(page.html(), /Not reviewed\. This is an inventory/);
  assert.match(page.html(), /<code>detections<\/code><span>row count unknown/);
  assert.deepEqual([...page.html().matchAll(/class="cd-bar [^>]*height:([\d.]+)/g)].map((m) => m[1]), ["50", "0", "0", "100"]); // months without records stay as gaps
  assert.deepEqual(maps.at(-1).layers.sites.map((s: any) => [s.lat, s.lon, s.count]), [[38.3, 141.5, 10]]);
  assert.match(page.html(), /Invented survey record/); assert.match(page.html(), /Not recorded/); assert.match(page.html(), /1,234/); assert.match(page.html(), /Other copy/);
  await japanese(); assert.match(page.html(), /10 試料 ＋対照 2/); assert.match(page.html(), /架空の調査の記録/);
  await page.click("すべてのデータセット"); assert.equal(place.search, "?view=catalogue"); assert.equal(page.text("h1"), "コンテキストカタログ");
});

test("a CTD dataset's page leads to the stations; an unknown dataset and a fault are said", async () => {
  const { page } = await visit("?view=catalogue&dataset=ctd-1", home);
  assert.match(page.html(), /3 casts · 1,200 depth readings/); assert.ok(page.links().some(([, url]) => url === "/?view=catalogue&ctd=stations")); assert.match(page.html(), /No source record has been written/);
  assert.match((await visit("?view=catalogue&dataset=gone", home)).page.html(), /not in the current catalogue/);
  let fails = true;
  const { page: failed } = await visit("?view=catalogue&dataset=ds-1", { ...home, "/catalogue/summary": () => fails ? 503 : summary });
  assert.match(failed.html(), /role="alert".*couldn't be loaded/); fails = false;
  await failed.click("Try again"); assert.match(failed.text("h1"), /RUN7/);
});

const coverage = { samples: 30, sites: 2, taxa: 3, first: "2023-01-05", last: "2023-06-01" };
const taxon = (name: string, detected: number, over: object = {}) => ({ name, rank: "species", family: "Mugilidae", samples_detected: detected, share: detected / 20, first: "2023-01-05", last: "2023-03-01", ...over });
const site = (id: string, over: object = {}) => ({ id, name: id, codes: ["X1"], projects: ["P1"], lat: 38.3, lon: 141.5, samples: 20, taxa: 2, first: "2023-01-05", last: "2023-03-01", samples_by_month: [{ month: "2023-01", samples: 12 }, { month: "2023-03", samples: 8 }],
  taxa_found: [taxon("Mugil cephalus", 10), taxon("Takifugu", 1, { rank: "genus", family: null })], taxa_listed: 2, temperature: [{ date: "2023-01-05", water_temp_c: 8.5, sst_c: 9.1 }, { date: "2023-03-01", water_temp_c: null, sst_c: 7 }], limits: ["Invented limit"], sources: [source], ...over });
const bay = site("Bay"), cape = site("Cape", { samples: 4, lat: null, lon: null, first: "2023-06-01", last: "2023-06-01", taxa: 1, samples_by_month: [{ month: "2023-06", samples: 4 }], taxa_found: [taxon("Mugil cephalus", 4, { share: 1 })], taxa_listed: 1 });
const found = (name: string, over: object = {}) => ({ name, rank: "species", class: "Actinopteri", order: "Mugiliformes", family: "Mugilidae", genus: "Mugil", samples_detected: 14, sites: 2, first: "2023-01-05", last: "2023-06-01", samples_total: 24, share: 14 / 24,
  by_year: [{ year: 2023, samples: 24, detected: 14, share: 14 / 24 }], by_month: [{ month: 1, samples: 12, detected: 10, share: 10 / 12 }], sites_detected: [{ id: "Bay", name: "Bay", lat: 38.3, lon: 141.5, samples: 20, detected: 10, share: 0.5, first: "2023-01-05", last: "2023-03-01" },
    { id: "Cape", name: "Cape", lat: null, lon: null, samples: 4, detected: 4, share: 1, first: "2023-06-01", last: "2023-06-01" }], limits: ["Invented limit"], sources: [source], ...over });
const genus = found("Mugil", { rank: "genus", samples_detected: 2, share: 2 / 24, sites: 1, by_year: [{ year: 2023, samples: 24, detected: 2, share: 2 / 24 }], by_month: [], sites_detected: [{ id: "Bay", name: "Bay", lat: 38.3, lon: 141.5, samples: 20, detected: 2, share: 0.1, first: "2023-01-05", last: "2023-01-05" }] });
const edna = { "/catalogue/edna/sites": { coverage, sites: [bay, cape] }, "/catalogue/edna/taxa": { coverage, taxa: [found("Mugil cephalus"), genus] },
  "/catalogue/edna/site": ({ id }: any) => ({ Bay: bay, Cape: cape } as any)[id] ?? 404, "/catalogue/edna/taxon": ({ name }: any) => ({ "Mugil cephalus": found("Mugil cephalus"), Mugil: genus } as any)[name] ?? 404 };
const ownSite = { ...site(KEY), name: "My pier", dataset_name: "My survey", unmatched: 1, method: "Net", collected_by: "Me", codes: [], projects: [], samples: 5, sst_source: null, taxa_found: [taxon("Mugil cephalus", 5, { share: 1 }), taxon("Bora", 1, { own: true, family: null })] };
const ownTaxon = { dataset: MINE, dataset_name: "My survey", method: "", collected_by: "", unmatched: 0, samples: 5, detected: 3, share: 0.6, by_month: [{ month: 2, samples: 5, detected: 3, share: 0.6 }],
  sites: [{ key: KEY, site: "My pier", lat: 38.4, lon: 141.6, samples: 5, detected: 3, share: 0.6, first: "2024-02-01", last: "2024-02-01" }] };
const mine = { "/my-data/sites": { sites: [{ dataset: MINE, dataset_name: "My survey", key: KEY, site: "My pier", samples: 5, lat: 38.4, lon: 141.6 }] }, "/my-data/site": ({ id, key }: any) => id === MINE && key === KEY ? ownSite : 404,
  "/my-data/taxon": ({ name }: any) => ({ name, datasets: [ownTaxon] }) };

test("the list of eDNA sites can be searched, and a site is opened from it", async () => {
  const { page, place, japanese } = await visit("?view=catalogue&sites=1", edna);
  assert.match(page.html(), /30 samples at 2 sites, 5 Jan 2023 – 1 Jun 2023/);
  assert.deepEqual(page.rows(), [["Bay", "20", "2", "5 Jan 2023 – 1 Mar 2023", "P1"], ["Cape", "4", "1", "1 Jun 2023", "P1"]]);
  assert.deepEqual(maps.at(-1).layers.sites.map((s: any) => s.key), ["Bay"]); // Cape has no coordinates
  assert.doesNotMatch(page.html(), /my sites/i);
  await page.change("Search sites by name, code or project", "cap"); assert.deepEqual(page.rows().map((r) => r[0]), ["Cape"]);
  await page.change("Search sites by name, code or project", "none"); assert.match(page.html(), /No site matches this search/);
  await japanese(); assert.match(page.html(), /検索に一致する地点はありません/); await page.change("地点名・コード・プロジェクトで検索", "");
  await page.click("Bay"); assert.equal(place.search, "?view=catalogue&site=Bay"); assert.equal(page.text("h1"), "Bay");
});

test("one's own sites appear only when switched on, apart from OCEAN's", async () => {
  const { page } = await visit("?view=catalogue&sites=1", edna, { mine });
  assert.doesNotMatch(page.html(), /My pier/);
  await page.change("Also show my sites", true);
  assert.deepEqual(page.rows(0), [["My pier", "5", "My survey"]]); assert.equal(page.rows(1).length, 2); assert.match(page.html(), /They aren't in OCEAN's totals/); assert.match(page.html(), /30 samples at 2 sites/);
  assert.deepEqual(maps.at(-1).layers.places.map((p: any) => [p.key, p.own]), [[OWN, true]]); assert.equal(localStorage.getItem("ocean:show-my-data"), "1");
  const { page: failed } = await visit("?view=catalogue&sites=1", edna, { mine: { "/my-data/sites": 503 }, shown: true });
  assert.match(failed.html(), /Your own data couldn't be loaded/); assert.equal(failed.rows().length, 2);
});

test("a site's page shows its samples, temperatures and taxa; one's own says whose it is", async () => {
  const asked: string[] = [], { page, japanese } = await visit("?view=catalogue&site=Bay", edna, { props: { onAsk: (q: string) => asked.push(q) } });
  assert.deepEqual(page.rows(page.html().split("<tbody").length - 2), [["Mugil cephalus", "Mugilidae", "10 / 20 (50%)", "5 Jan 2023 – 1 Mar 2023"], ["TakifuguGenus", "—", "1 / 20 (5%)", "5 Jan 2023 – 1 Mar 2023"]]);
  assert.match(page.html(), /Temperature at Bay on each sampling day: 7–10 °C/); assert.match(page.html(), /Invented limit/); assert.match(page.html(), /Jan 2023<\/span><span>Mar 2023/);
  await page.click("Ask OCEAN about this site"); assert.match(asked[0], /at Bay/);
  await japanese(); assert.match(page.html(), /この地点で検出された分類群/);
  assert.match((await visit("?view=catalogue&site=Nowhere", edna)).page.html(), /This site is not in the eDNA data/);
  const own = (await visit(`?view=catalogue&site=${encodeURIComponent(OWN)}`, edna, { mine, props: { onAsk() {} } })).page;
  assert.equal(own.text("h1"), "My pier"); assert.match(own.html(), /Only you can see it, and OCEAN hasn't reviewed it/); assert.match(own.html(), /1 name isn't matched/); assert.doesNotMatch(own.html(), /Ask OCEAN|Invented limit/);
  assert.ok(!own.links().some(([name]) => name === "Bora")); assert.ok(own.links().some(([name]) => name === "Mugil cephalus"));
  assert.match((await visit(`?view=catalogue&site=${encodeURIComponent(OWN)}`, edna, { mine: { "/my-data/site": 404 } })).page.html(), /Its dataset may be turned off or deleted/);
});

test("taxa can be narrowed to species, and a taxon's page shows where and when it was found", async () => {
  const { page } = await visit("?view=catalogue&taxa=1", edna);
  assert.deepEqual(page.rows().map((r) => [r[0], r[2]]), [["Mugil cephalus", "14 (58%)"], ["MugilGenus", "2 (8%)"]]);
  await page.change("Species only", true); assert.deepEqual(page.rows().map((r) => r[0]), ["Mugil cephalus"]);
  await page.click("Mugil cephalus"); assert.equal(page.text("h1"), "Mugil cephalus"); assert.match(page.html(), /Species · Actinopteri › Mugiliformes › Mugilidae › Mugil/); assert.match(page.html(), /2023: 14 of 24 samples \(58%\)/);
  assert.match(page.html(), /10 \/ 20 \(50%\)/); assert.doesNotMatch(page.html(), /In my data/);
  assert.match((await visit("?view=catalogue&taxon=Mugil", edna)).page.html(), /Identified to genus only/);
  const own = (await visit("?view=catalogue&taxon=Mugil%20cephalus", edna, { mine, shown: true })).page;
  assert.match(own.html(), /Detected in 3 of 5 samples \(60%\)/); assert.match(own.html(), /Method: not recorded/); assert.match(own.html(), /14 \/ 24 \(58%\)/); assert.deepEqual(maps.at(-1).layers.places.map((p: any) => p.key), [OWN]);
});

test("two sites are compared by share of samples, with what makes that uncertain", async () => {
  const { page, place, japanese } = await visit("?view=catalogue&compare=sites&a=Bay", edna);
  assert.doesNotMatch(page.html(), /Compare with care/);
  await page.change("Site 2", "cape"); assert.equal(place.went.length, 0); // a typed name waits
  await page.change("Site 2", "Cape"); assert.equal(place.search, "?view=catalogue&compare=sites&a=Bay&b=Cape");
  assert.match(page.html(), /Cape has only 4 samples/); assert.match(page.html(), /never sampled in the same calendar month/); assert.match(page.html(), /periods don't overlap/);
  const table = () => page.rows(page.html().split("<tbody").length - 2);
  assert.deepEqual(table(), [["Mugil cephalus", "50% 10 / 20", "100% 4 / 4"], ["TakifuguGenus", "5% 1 / 20", "0% 0 / 4"]]);
  await page.click("Only Bay 1"); assert.deepEqual(table().map((r) => r[0]), ["TakifuguGenus"]);
  await page.click("Only Cape 0"); assert.match(page.html(), /Nothing matches this filter/);
  await japanese(); assert.match(page.html(), /比較の際の注意/);
  assert.match((await visit("?view=catalogue&compare=sites&a=Bay&b=Bay", edna)).page.html(), /Both sides are the same/);
  assert.match((await visit("?view=catalogue&compare=sites&a=Bay&b=Nowhere", edna)).page.html(), /One of these sites isn't available/);
});

test("one's own site can be compared with OCEAN's, and an unmatched name is unknown there, not missing", async () => {
  const { page } = await visit(`?view=catalogue&compare=sites&a=${encodeURIComponent(OWN)}&b=Bay`, edna, { mine });
  assert.match(page.html(), /Your own sites are in the list/); assert.match(page.html(), /value="My pier \(my data: My survey\)"/); assert.match(page.html(), /different surveys/); assert.match(page.html(), /Your data: My survey\. Not reviewed by OCEAN/);
  const bora = page.rows(page.html().split("<tbody").length - 2).find((r) => r[0] === "Bora")!; assert.deepEqual(bora, ["Bora", "20% 1 / 5", "Unknown"]);
  assert.match((await visit("?view=catalogue&compare=sites", edna, { mine: { "/my-data/sites": 503 } })).page.html(), /Your own sites couldn't be loaded/);
});

test("two taxa are compared over the same samples, and a genus with its species is explained", async () => {
  const { page } = await visit("?view=catalogue&compare=taxa&a=Mugil&b=Mugil%20cephalus", edna);
  assert.match(page.html(), /Mugil cephalus belongs to Mugil/); assert.match(page.html(), /14 \/ 24 \(58%\)/);
  assert.deepEqual(page.rows(page.html().split("<tbody").length - 2), [["Bay", "10% 2 / 20", "50% 10 / 20"], ["Cape", "0% 0 / 4", "100% 4 / 4"]]); // few samples come last
  await page.click("Sites"); assert.match(page.html(), /Site 1/);
  assert.match((await visit("?view=catalogue&compare=taxa&a=Mugil&b=Nothing", edna)).page.html(), /not in the eDNA data/);
});

const surface = (cast: string, date: string, median: number | null) => ({ cast, date, n: median === null ? 0 : 5, median, min: median, max: median });
const casts = [{ id: "c1", date: "2024-01-10", depth_max: 20, readings: 3, measures: ["temperature_c"] }, { id: "c2", date: "2024-02-10", depth_max: 22.5, readings: 4, measures: ["temperature_c", "salinity"] }];
const station = { id: "Onagawa:s1", area: "Onagawa", station: "s1", casts: 2, readings: 7, first: "2024-01-10", last: "2024-02-10", depth_min: 0, depth_max: 22.5, measures: [{ id: "temperature_c", unit: "°C", casts: 2 }, { id: "salinity", unit: null, casts: 1 }], cast_list: casts,
  near_surface: { depth_m: 5, series: { temperature_c: [surface("c1", "2024-01-10", 9.5), surface("c2", "2024-02-10", 8)], salinity: [surface("c1", "2024-01-10", null), surface("c2", "2024-02-10", 33.1)] } }, limits: ["Invented limit"], sources: [source] };
const cast = (id: string, over: object = {}) => ({ station: station.id, id, date: casts.find((c) => c.id === id)!.date, readings: 4, one_way: true, depth: [0, 1, null, 10], measures: [{ id: "temperature_c", unit: "°C", readings: 3, values: [9, 8.5, 8, 7] }, { id: "salinity", unit: null, readings: 2, values: [33, null, 33, 34] }], ...over });
const ctd = { "/catalogue/sources": register, "/catalogue/ctd/stations": { coverage: { casts: 2, stations: 1, areas: 1, first: "2024-01-10", last: "2024-02-10" }, stations: [station], limits: [], sources: [source] },
  "/catalogue/ctd/station": ({ id }: any) => id === station.id ? station : 404, "/catalogue/ctd/cast": ({ id }: any) => id === "c1" ? cast("c1", { one_way: false }) : id === "c2" ? cast("c2") : 404 };
const CAST = "e".repeat(16), ownStation = { ...station, id: KEY, area: "", station: "Pier", dataset_name: "My casts", method: "", collected_by: "Me", limits: [], sources: [], measures: [{ id: "temperature", unit: "°F", casts: 1 }], casts: 1, cast_list: [{ id: CAST, label: "First", date: "2024-03-01", depth_max: 3, readings: 2, measures: ["temperature"] }],
  near_surface: { depth_m: 5, series: { temperature: [surface(CAST, "2024-03-01", 48)] } } };
const mineCtd = { "/my-data/stations": { stations: [{ dataset: MINE, dataset_name: "My casts", key: KEY, station: "Pier", casts: 1 }] }, "/my-data/station": ownStation,
  "/my-data/station-cast": { station: KEY, id: CAST, date: "2024-03-01", readings: 2, one_way: true, depth: [1, 3], measures: [{ id: "temperature", unit: "°F", readings: 2, values: [48, 47] }] } };

test("CTD stations are listed by area, with what was measured in only some casts", async () => {
  const { page, japanese } = await visit("?view=catalogue&ctd=stations", ctd, { mine: mineCtd });
  assert.match(page.html(), /2 casts at 1 station/); assert.deepEqual(page.rows(), [["s1", "2", "10 Jan 2024 – 10 Feb 2024", "0–22.5 m", "Water temperature, Salinity (1 of 2 casts)"]]); assert.match(page.html(), /Invented survey record/);
  await page.change("Also show my stations", true); assert.deepEqual(page.rows(0), [["Pier", "1", "My casts"]]);
  await japanese(); assert.match(page.html(), /女川/);
});

test("a CTD station opens on its latest cast; another cast or measurement changes the charts and the address", async () => {
  const { page, place, asked, japanese } = await visit("?view=catalogue&ctdstation=Onagawa%3As1", ctd);
  const cards = () => asked.filter(([path]) => path === "/catalogue/ctd/cast").map(([, body]) => body.id);
  assert.equal(page.text("h1"), "Onagawa s1"); assert.deepEqual(cards(), ["c2"]); assert.match(page.html(), /Position<\/dt><dd>Not recorded/);
  assert.match(page.html(), /Water temperature \(°C\) by depth, 10 Feb 2024: 7 °C to 9 °C, surface at the top/); assert.match(page.html(), /Salinity \(unit not stated\)/); assert.match(page.html(), /2 readings, 1 missing/);
  await page.click("Earlier"); assert.match(place.search, /cast=c1/); assert.deepEqual(cards(), ["c2", "c1"]); assert.match(page.html(), /went down and came back up/);
  await page.change("Measurement", "salinity"); assert.match(place.search, /cast=c1&measure=salinity/); assert.match(page.html(), /1 cast has no reading and is left as a gap/);
  await japanese(); assert.match(page.html(), /女川 s1/); assert.match(page.html(), /単位の記載なし/);
  assert.match((await visit("?view=catalogue&ctdstation=Onagawa%3As9", ctd)).page.html(), /This station is not in the CTD data/);
  assert.match((await visit("?view=catalogue&ctdstation=Onagawa%3As1&cast=c9", ctd)).page.html(), /This cast is not at this station/);
});

test("one's own station has its own page, and stands beside OCEAN's without a shared scale when units differ", async () => {
  const own = (await visit(`?view=catalogue&ctdstation=${encodeURIComponent(OWN)}`, ctd, { mine: mineCtd })).page;
  assert.equal(own.text("h1"), "Pier"); assert.match(own.html(), /Measured by: Me/); assert.match(own.html(), /1 Mar 2024 · First/); assert.doesNotMatch(own.html(), /99999 is treated/);
  const { page, place } = await visit("?view=catalogue&ctdstation=Onagawa%3As1", ctd, { mine: mineCtd, shown: true });
  await page.change("My station", OWN); assert.ok(place.search.includes(`beside=${encodeURIComponent(OWN)}`));
  assert.match(page.html(), /The units differ \(OCEAN: °C, yours: °F\)/); assert.match(page.html(), /My data: Pier, 1 Mar 2024/); assert.match(page.html(), /47 °F to 48 °F/);
  // The values on the axes of the two surface charts that stand side by side.
  const axes = (html: string) => html.split('class="ctd-pair"')[1].split('<figure class="ec-figure ctd-surface"').slice(1).map((chart) => [...chart.matchAll(/text-anchor="end" class="ec-tick">([\d.]+)</g)].map((m) => Number(m[1])));
  const [theirs, ours] = axes(page.html()); assert.ok(Math.max(...theirs) < 15 && Math.min(...ours) > 40, `${theirs} and ${ours}`);
  const celsius = { ...mineCtd, "/my-data/station": { ...ownStation, measures: [{ id: "temperature", unit: "°C", casts: 1 }] } };
  const alike = (await visit(`?view=catalogue&ctdstation=Onagawa%3As1&beside=${encodeURIComponent(OWN)}`, ctd, { mine: celsius, shown: true })).page;
  assert.match(alike.html(), /Both are in °C/); const [left, right] = axes(alike.html()); assert.ok(left.length > 1); assert.deepEqual(left, right);
  assert.match((await visit(`?view=catalogue&ctdstation=${encodeURIComponent(OWN)}`, ctd, { mine: {} })).page.html(), /Its dataset may be turned off or deleted, or its files replaced/);
});

test("the preview's catalogue shows its sample records and opens one", async () => {
  browser();
  const { CatalogueView } = load("catalogue-view"), { parseLocation } = load("state"), moves: any[] = [];
  const props = (nodeId: string, locale = "en") => ({ location: { ...parseLocation("?view=catalogue"), nodeId }, locale, scenario: "ready", navigate: (patch: object) => moves.push(patch), onContext() {}, recover() {} });
  const page = await open(CatalogueView, props("catalogue-home"));
  assert.match(page.html(), /Find data and context/); assert.match(page.html(), /Synthetic inventory/);
  await page.click("Browse data"); assert.equal(moves.length, 1);
  await page.update(props("ctd-2022")); assert.match(page.html(), /CTD/); assert.doesNotMatch(page.html(), /Find data and context/);
  await page.update(props("catalogue-home", "ja")); assert.match(page.html(), /データとコンテキストを探す/);
});
