import assert from "node:assert/strict";
import test from "node:test";
import { createCatalogueClient } from "../src/catalogue-service.ts";
import { catalogueMode, datasetName, datasetUrl, distinctNames, formatPeriod, groupSummary, matchesSearch, parseSummary, recordSummary, technicalUrl, yearValue, type CatalogueSummary } from "../src/catalogue-summary.ts";

const S = "a".repeat(64);
const text = (en: string) => ({ en, ja: en });
const summary: CatalogueSummary = {
  schema_version: "ocean-catalogue-summary-v1", access_revision: "r1",
  snapshots: [{ snapshot_id: S, label: text("All") }],
  datasets: [
    { snapshot_id: S, id: "e1", family: "edna_metabarcoding", title: text("ANEMONE — 2022EarthWatch"), collection: null, project: "2022EarthWatch",
      tables: { occurrences: 12 }, period: { start: "2022-07", end: "2022-09" }, months: [["2022-07", 8], ["2022-09", 2]], review: "not_reviewed", availability: "available", samples: { total: 12, controls: 2 }, runs: ["2022EarthWatchRUN01", "2022EarthWatchRUN02"] },
    { snapshot_id: S, id: "e2", family: "edna_metabarcoding", title: text("ANEMONE — 2017Tokyo"), collection: null, project: "2017Tokyo",
      tables: { occurrences: 3 }, period: { start: "2017-12", end: "2017-12" }, months: [["2017-12", 3]], review: "not_reviewed", availability: "available", samples: { total: 3, controls: 0 } },
    { snapshot_id: S, id: "c1", family: "ctd", title: text("Onagawa CTD"), collection: null, project: null,
      tables: { casts: 162, depth_observations: 10955 }, period: { start: "2024-01", end: "2026-03" }, months: [["2024-01", 4]], review: "not_reviewed", availability: "available" },
    { snapshot_id: S, id: "s1", family: "remote_sensing", title: text("MUR"), collection: null, project: null,
      tables: { observations: 1455 }, period: { start: "2020-01-01", end: "2023-12-31" }, months: [], review: "not_reviewed", availability: "available",
      area: { south: 38, north: 39, west: 141, east: 142 }, missing_days: 6 },
  ],
  sites: [[34.96, 139.81, "2022EarthWatch", 8], [35.6, 139.7, "2017Tokyo", 3]],
};

test("a valid summary and the building reply parse; anything else is refused", () => {
  assert.equal(parseSummary(structuredClone(summary))?.status, "ready");
  assert.deepEqual(parseSummary({ status: "building", retry_after: 1000 }), { status: "building", retryAfter: 60 });
  assert.equal(parseSummary({ ...summary, schema_version: "x" }), null);
  assert.equal(parseSummary({ ...summary, sites: [[95, 0, null, 1]] }), null);
  assert.equal(parseSummary({ ...summary, datasets: [{ ...summary.datasets[0], months: [["2022-7", 1]] }] }), null);
  assert.equal(parseSummary({ ...summary, datasets: [{ ...summary.datasets[0], family: "other" }] }), null);
});

test("datasets group by source in a fixed order, eDNA by project", () => {
  const groups = groupSummary(summary);
  assert.deepEqual(groups.map((g) => g.family), ["edna_metabarcoding", "remote_sensing", "ctd"]);
  const edna = groups[0];
  assert.deepEqual(edna.period, { start: "2017-12", end: "2022-09" });
  assert.deepEqual(edna.projects.map((p) => [p.project, p.samples, p.controls, p.sites]), [["2017Tokyo", 3, 0, 1], ["2022EarthWatch", 12, 2, 1]]);
  assert.deepEqual(groups[2].projects, []);
});

test("records are described in words, controls apart", () => {
  assert.equal(recordSummary(summary.datasets[0], "en"), "10 samples + 2 controls");
  assert.equal(recordSummary(summary.datasets[2], "en"), "162 casts · 10,955 depth readings");
  assert.equal(recordSummary(summary.datasets[3], "en"), "1,455 daily values (6 days missing)");
});

test("eDNA datasets are named by run; others keep their title", () => {
  assert.equal(datasetName(summary.datasets[0], "en"), "Sequencing runs 2022EarthWatchRUN01, 2022EarthWatchRUN02");
  assert.equal(datasetName(summary.datasets[1], "en"), "ANEMONE — 2017Tokyo");
  assert.equal(datasetName(summary.datasets[2], "en"), "Onagawa CTD");
  assert.ok(matchesSearch(summary.datasets[0], "run02"));
  assert.equal(parseSummary({ ...summary, datasets: [{ ...summary.datasets[0], runs: [1] }] }), null);
  assert.equal(parseSummary({ ...summary, datasets: [{ ...summary.datasets[0], sites: [[1, 2, 3]] }] })?.status, "ready");
  assert.equal(parseSummary({ ...summary, datasets: [{ ...summary.datasets[0], sites: [[1, 2]] }] }), null);
  const twin = { ...summary.datasets[0], id: "e3", period: { start: "2023-01", end: "2023-02" } };
  const names = distinctNames([summary.datasets[0], twin, summary.datasets[1]], "en");
  assert.equal(names.get("e3"), "Sequencing runs 2022EarthWatchRUN01, 2022EarthWatchRUN02 · Jan 2023 – Feb 2023");
  assert.equal(names.get("e2"), "ANEMONE — 2017Tokyo");
});

test("periods read plainly and place on a year axis", () => {
  assert.equal(formatPeriod({ start: "2024-01", end: "2026-03" }, "en"), "Jan 2024 – Mar 2026");
  assert.equal(formatPeriod({ start: "2020-01-01", end: "2023-12-31" }, "ja"), "2020年1月1日 – 2023年12月31日");
  assert.equal(formatPeriod(null, "en"), "Dates not recorded");
  assert.equal(yearValue("2024-01"), 2024);
  assert.equal(yearValue("2026-03", true), 2026 + 3 / 12);
  assert.ok(matchesSearch(summary.datasets[0], "earthwatch") && matchesSearch(summary.datasets[2], "ctd") && !matchesSearch(summary.datasets[2], "anemone"));
});

test("the address chooses the overview, a dataset page or the detailed browser", () => {
  assert.deepEqual(catalogueMode("?view=catalogue"), { kind: "home" });
  assert.deepEqual(catalogueMode(new URL(datasetUrl(summary.datasets[0]), "http://x").search), { kind: "dataset", id: "e1", snapshotId: S });
  assert.deepEqual(catalogueMode(new URL(technicalUrl(summary.datasets[0], "tables"), "http://x").search), { kind: "browser" });
  assert.deepEqual(catalogueMode("?view=catalogue&source=anemone"), { kind: "browser" });
  assert.deepEqual(catalogueMode("?view=catalogue&tree=1"), { kind: "browser" });
  assert.deepEqual(catalogueMode("?view=catalogue&dataset=../x"), { kind: "home" });
});

test("the client asks for the summary and accepts the building reply", async () => {
  const calls: string[] = [];
  const client = createCatalogueClient({ fetcher: async (input) => { calls.push(input); return new Response(JSON.stringify({ status: "building", retry_after: 10 }), { status: 202, headers: { "Content-Type": "application/json" } }); } });
  assert.deepEqual(await client.summary!(), { status: "building", retryAfter: 10 });
  assert.deepEqual(calls, ["/catalogue/summary"]);
});
