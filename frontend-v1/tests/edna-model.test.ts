import assert from "node:assert/strict";
import test from "node:test";
import { catalogueMode } from "../src/catalogue-summary.ts";
import { formatDay, matches, monthRange, parseReleases, parseSite, parseSites, parseTaxon, percent, siteUrl, sitesUrl, span, taxaUrl, taxonUrl, ownSitePlaces } from "../src/edna-model.ts";

const search = (url: string) => new URL(url, "http://x").search;

test("catalogue addresses for the eDNA pages round-trip through catalogueMode", () => {
  assert.deepEqual(catalogueMode(search(sitesUrl())), { kind: "sites" });
  assert.deepEqual(catalogueMode(search(taxaUrl())), { kind: "taxa" });
  assert.deepEqual(catalogueMode(search(siteUrl("Mutsu Bay-1"))), { kind: "site", id: "Mutsu Bay-1" });
  assert.deepEqual(catalogueMode(search(taxonUrl("Engraulis japonicus"))), { kind: "taxon", name: "Engraulis japonicus" });
});

test("unsafe or oversized names fall back to the catalogue home", () => {
  assert.deepEqual(catalogueMode("?view=catalogue&site=%3Cscript%3E"), { kind: "home" });
  assert.deepEqual(catalogueMode(`?view=catalogue&taxon=${"a".repeat(161)}`), { kind: "home" });
  assert.deepEqual(catalogueMode("?view=catalogue&sites=0"), { kind: "home" });
});

test("percent keeps small shares visible and missing shares as a dash", () => {
  assert.equal(percent(0.4812, "en"), "48%");
  assert.equal(percent(0.004, "en"), "<1%");
  assert.equal(percent(0, "en"), "0%");
  assert.equal(percent(null, "ja"), "—");
});

test("dates are written per locale", () => {
  assert.equal(formatDay("2017-12-18", "en"), "18 Dec 2017");
  assert.equal(formatDay("2017-12-18", "ja"), "2017年12月18日");
  assert.equal(span("2020-01-02", "2020-01-02", "en"), "2 Jan 2020");
  assert.equal(span(null, "2020-01-02", "en"), "—");
});

test("monthRange fills months without samples, across a year end", () => {
  assert.deepEqual(monthRange([{ month: "2020-11", samples: 3 }, { month: "2021-02", samples: 1 }]), [
    { month: "2020-11", samples: 3 }, { month: "2020-12", samples: 0 }, { month: "2021-01", samples: 0 }, { month: "2021-02", samples: 1 },
  ]);
  assert.deepEqual(monthRange([]), []);
});

test("search ignores case and extra spaces", () => {
  assert.ok(matches("Engraulis japonicus Engraulidae", "  ENGRAULIS   jap"));
  assert.ok(matches("anything", " "));
  assert.ok(!matches("Sebastes", "takifugu"));
});

test("parsers reject responses of the wrong shape or for another page", () => {
  const coverage = { samples: 1, sites: 1, taxa: 1, first: null, last: null };
  assert.equal(parseSites({ coverage, sites: [{ id: "A", samples: 2 }] }).sites.length, 1);
  assert.throws(() => parseSites({ coverage, sites: [{ id: "A", samples: -1 }] }));
  const site = { id: "A", samples_by_month: [], taxa_found: [], temperature: [] };
  assert.equal(parseSite(site, "A").id, "A");
  assert.throws(() => parseSite(site, "B"));
  const taxon = { name: "Sebastes", by_year: [], by_month: [], sites_detected: [] };
  assert.equal(parseTaxon(taxon, "Sebastes").name, "Sebastes");
  assert.throws(() => parseTaxon({ ...taxon, by_year: null }, "Sebastes"));
  const release = { id: "anemone-2026-12-02", released: "2026-12-02", totals: {}, added: {} };
  assert.equal(parseReleases({ schema_version: "ocean-data-releases-v1", releases: [release] })[0].id, release.id);
  assert.throws(() => parseReleases({ schema_version: "v0", releases: [release] }));
});

test("answer figures: malformed ones are dropped, labels read well, saved chats stay under the size limit", async () => {
  const { columnLabel, parseFigures, withinBudget } = await import("../src/answer-figures.ts");
  const share = { kind: "share", by: "sst", taxon: "Sebastes", split_at_c: 18.5, columns: [{ key: "cooler", samples: 4, detected: 1 }, { key: "warmer", samples: 4, detected: 3 }] };
  assert.equal(parseFigures([share, { kind: "table" }, { ...share, columns: [{ key: "x", samples: 1, detected: 2 }] }, null]).length, 1);
  assert.equal(parseFigures([share, share, share, share]).length, 3);
  assert.deepEqual(parseFigures("nope"), []);
  assert.equal(columnLabel(share as never, "cooler", "en"), "Cooler (< 18.5 °C)");
  assert.equal(columnLabel(share as never, "warmer", "ja"), "高水温（18.5 °C 以上）");
  const big = { kind: "map", taxon: null, points: Array.from({ length: 150 }, (_, i) => ({ label: `Site ${i}`, lat: 35, lon: 139, samples: i })) };
  const messages = Array.from({ length: 10 }, (_, i) => ({ role: "assistant", text: `answer ${i}`, figures: [big] }));
  const kept = withinBudget(messages, 40_000);
  assert.ok(JSON.stringify(kept).length <= 40_000);
  assert.equal(kept[9].figures?.length, 1);
  assert.equal(kept[0].figures, undefined);
  assert.equal(messages[0].figures.length, 1);
});

test("a person's own sites become rings for the map, only where the file says where they are", () => {
  const row = { dataset: "d1", dataset_name: "Survey", key: "k1", site: "Bay", samples: 1, lat: 38.2, lon: 141.2 };
  const places = ownSitePlaces([row, { ...row, key: "k2", lat: null, lon: null }, { ...row, key: "k3", lat: undefined, lon: undefined }, { ...row, key: "k4", lat: 0, lon: 141, samples: 3 }], "en");
  assert.deepEqual(places.map((p) => [p.key, p.lat, p.own]), [["my:d1:k1", 38.2, true], ["my:d1:k4", 0, true]]);
  assert.equal(places[0].label, "Bay (my data, Survey): 1 sample"); assert.ok(places[1].label.endsWith("3 samples"));
  assert.ok(ownSitePlaces([row], "ja")[0].label.includes("マイデータ"));
});
