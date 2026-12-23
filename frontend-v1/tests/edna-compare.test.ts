import assert from "node:assert/strict";
import test from "node:test";
import { calendarMonths, compareSiteTaxa, compareTaxonSites, contains, countGroups, pairShares, seasonOverlap, siteCautions, siteNames } from "../src/edna-compare.ts";
import { catalogueMode } from "../src/catalogue-summary.ts";
import { compareUrl, mySiteId, parseMySite, type EdnaSitePage, type EdnaTaxonPage } from "../src/edna-model.ts";

const site = (name: string, samples: number, taxa: Record<string, number>, months: Record<string, number>, extra: Partial<EdnaSitePage> = {}): EdnaSitePage => {
  const found = Object.entries(taxa).map(([n, d]) => ({ name: n, rank: "species", family: "F", samples_detected: d, share: d / samples, first: null, last: null }));
  const keys = Object.keys(months).sort();
  return { id: name, name, codes: [], projects: [], lat: null, lon: null, samples, taxa: found.length, first: `${keys[0]}-01`, last: `${keys.at(-1)}-28`,
    samples_by_month: keys.map((month) => ({ month, samples: months[month] })), taxa_found: found, taxa_listed: found.length, temperature: [], limits: [], sources: [], ...extra };
};
const taxon = (name: string, rank: string, sites: Record<string, [number, number]>, extra: Partial<EdnaTaxonPage> = {}): EdnaTaxonPage => ({
  name, rank, class: "C", order: "O", family: "F", genus: null, samples_detected: 1, sites: 1, first: null, last: null, samples_total: 100, share: 0.01, by_year: [], by_month: [],
  sites_detected: Object.entries(sites).map(([id, [detected, samples]]) => ({ id, name: id, lat: null, lon: null, samples, detected, share: detected / samples, first: null, last: null })), limits: [], sources: [], ...extra });

test("sites compare shares of samples, largest difference first, with zero where a taxon was not detected", () => {
  const a = site("A", 100, { x: 90, y: 50, z: 10 }, { "2020-06": 100 }), b = site("B", 20, { y: 10, x: 2, w: 1 }, { "2020-06": 20 });
  const rows = compareSiteTaxa(a, b);
  assert.deepEqual(rows.map((r) => [r.key, r.group]), [["x", "both"], ["z", "a"], ["w", "b"], ["y", "both"]]);
  assert.equal(rows[3].a!.share, rows[3].b!.share); // 50 of 100 equals 10 of 20
  assert.deepEqual(rows[1].b, { detected: 0, samples: 20, share: 0 });
  assert.deepEqual(countGroups(rows), { both: 2, a: 1, b: 1, unknown: 0 });
});
test("a taxon missing from a shortened list is unknown, never 'only at the other site'", () => {
  const a = site("A", 100, { x: 90 }, { "2020-06": 100 }, { taxa: 576 }), b = site("B", 20, { x: 5, w: 20 }, { "2020-06": 20 });
  const w = compareSiteTaxa(a, b).find((r) => r.key === "w")!;
  assert.equal(w.group, "unknown"); assert.equal(w.a, null);
  assert.equal(compareSiteTaxa(b, a).find((r) => r.key === "w")!.group, "unknown");
  assert.equal(compareSiteTaxa(a, b).at(-1)!.key, "w");
  assert.deepEqual(siteCautions(a, b), [{ kind: "cut", site: "A", listed: 1, taxa: 576 }]);
});
test("cautions flag few samples, different seasons and periods that don't meet", () => {
  const summer = site("S", 12, { x: 1 }, { "2020-07": 6, "2021-08": 6 }), winter = site("W", 2, { x: 1 }, { "2022-01": 1, "2022-08": 1 });
  assert.equal(seasonOverlap(summer, summer), 1); assert.equal(seasonOverlap(summer, winter), 0.5);
  const january = site("J", 9, { x: 1 }, { "2022-01": 9 });
  assert.deepEqual(siteCautions(summer, january), [{ kind: "few", site: "J", samples: 9 }, { kind: "season", shared: 0 }, { kind: "years" }]);
  assert.deepEqual(siteCautions(summer, summer), []);
  assert.deepEqual(calendarMonths(winter), [1, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0]);
});
test("taxa compare over the same samples by period and by site", () => {
  const pairs = pairShares([{ year: 2021, samples: 10, detected: 5 }, { year: 2020, samples: 4, detected: 1 }], [{ year: 2020, samples: 4, detected: 0 }, { year: 2021, samples: 10, detected: 1 }], "year");
  assert.deepEqual(pairs.map((p) => [p.key, p.a.share, p.b.share]), [["2020", 0.25, 0], ["2021", 0.5, 0.1]]);
  const rows = compareTaxonSites(taxon("a", "species", { P: [5, 10], Q: [1, 4] }), taxon("b", "species", { P: [5, 10], R: [2, 2] }));
  assert.deepEqual(rows.map((r) => [r.key, r.group, r.a!.detected, r.b!.detected]), [["P", "both", 5, 5], ["R", "b", 0, 2], ["Q", "a", 1, 0]]); // P has 10 samples; the others have too few to lead the list
});
test("a genus and its own species are recognised as overlapping names", () => {
  const genus = taxon("Takifugu", "genus", {}, { genus: "Takifugu" }), species = taxon("Takifugu alboplumbeus", "species", {}, { genus: "Takifugu" });
  assert.deepEqual(contains(species, genus), { broad: "Takifugu", narrow: "Takifugu alboplumbeus" });
  assert.equal(contains(species, taxon("Mugil cephalus", "species", {}, { genus: "Mugil" })), null);
  assert.equal(contains(genus, genus), null);
});
test("comparison addresses round-trip; unsafe names are dropped", () => {
  const mode = (url: string) => catalogueMode(new URL(url, "http://x").search);
  assert.deepEqual(mode(compareUrl("sites", "Mutsu Bay-1", "A&B")), { kind: "compare", of: "sites", a: "Mutsu Bay-1", b: "A&B" });
  assert.deepEqual(mode(compareUrl("taxa", "Engraulis japonicus")), { kind: "compare", of: "taxa", a: "Engraulis japonicus", b: null });
  assert.deepEqual(mode("/?view=catalogue&compare=taxa&a=%3Cb%3E&b="), { kind: "compare", of: "taxa", a: null, b: null });
  assert.deepEqual(mode("/?view=catalogue&compare=other"), { kind: "home" });
});

test("a name OCEAN doesn't have is unknown there, never missing", () => {
  const months = { "2020-06": 10 }, dataset = "0123456789abcdef0123456789abcdef", own = { dataset, name: "Survey", unmatched: 1, method: "", collectedBy: "" };
  const ocean = site("Bay", 10, { x: 5, y: 1 }, months), mine = site("Bay", 10, { x: 5, odd: 9 }, months, { own });
  mine.taxa_found[1].own = true;
  const rows = compareSiteTaxa(mine, ocean), odd = rows.find((r) => r.key === "odd")!;
  assert.equal(odd.group, "unknown"); assert.equal(odd.b, null); assert.equal(odd.own, true); assert.equal(rows.at(-1), odd);
  assert.equal(rows.find((r) => r.key === "y")!.group, "b"); assert.equal(compareSiteTaxa(ocean, mine).find((r) => r.key === "odd")!.a, null);
  assert.deepEqual(siteCautions(mine, ocean), [{ kind: "methods" }, { kind: "names", site: "Bay", names: 1 }]);
  assert.deepEqual(siteNames(mine, ocean, "my data"), ["Bay (my data)", "Bay"]);
  // Two of the person's own sites are comparable name by name; the same survey needs no caution about methods.
  const other = site("Cape", 10, { x: 5 }, months, { own: { ...own, unmatched: 0 } });
  assert.equal(compareSiteTaxa(mine, other).find((r) => r.key === "odd")!.group, "a");
  assert.deepEqual(siteCautions(mine, other), []);
  assert.deepEqual(siteCautions(mine, { ...other, own: { ...other.own!, dataset: "f".repeat(32) } }), [{ kind: "methods" }]);
  assert.deepEqual(siteNames(mine, other, "my data"), ["Bay (Survey)", "Cape (Survey)"]);
});
test("addresses carry a person's own site as a key, never its name", () => {
  const id = mySiteId("0123456789abcdef0123456789abcdef", "0123456789abcdef");
  assert.deepEqual(catalogueMode(new URL(compareUrl("sites", id, "Bay"), "http://x").search), { kind: "compare", of: "sites", a: id, b: "Bay" });
  assert.deepEqual(parseMySite(id), { dataset: "0123456789abcdef0123456789abcdef", key: "0123456789abcdef" });
  assert.equal(parseMySite("my:123:Bay"), null); assert.equal(parseMySite("Bay"), null);
  assert.equal(parseMySite("my:0123456789abcdef0123456789abcdef:Bay"), null);
});
