import assert from "node:assert/strict";
import test from "node:test";
import { catalogueMode } from "../src/catalogue-summary.ts";
import { areaName, axisTicks, counterpart, depthRange, measureLabel, neighbours, parseCast, parseStation, parseStations, rangeOf, runs, skipsMonth, stationsUrl, stationUrl, withUnit, yearMarks } from "../src/ctd-model.ts";

const mode = (url: string) => catalogueMode(new URL(url, "http://x").search);

test("CTD addresses round-trip with the chosen cast and measurement", () => {
  assert.deepEqual(mode(stationsUrl()), { kind: "ctd-stations" });
  assert.deepEqual(mode(stationUrl("Onagawa:s1")), { kind: "ctd-station", id: "Onagawa:s1", cast: null, measure: null, beside: null, besideCast: null });
  assert.deepEqual(mode(stationUrl("A & B:s1", "2024-01-O-s1", "do_mg_l")), { kind: "ctd-station", id: "A & B:s1", cast: "2024-01-O-s1", measure: "do_mg_l", beside: null, besideCast: null });
});

test("unsafe CTD addresses fall back, and other catalogue addresses are not affected", () => {
  assert.deepEqual(mode("/?view=catalogue&ctdstation=%3Cb%3E"), { kind: "home" });
  assert.deepEqual(mode("/?view=catalogue&ctd=1"), { kind: "home" });
  assert.deepEqual(mode("/?view=catalogue&ctdstation=A:s1&cast=%3Cb%3E&measure=a%20b"), { kind: "ctd-station", id: "A:s1", cast: null, measure: null, beside: null, besideCast: null });
  assert.deepEqual(mode("/?view=catalogue&sites=1"), { kind: "sites" });
});

test("axis steps are round and cover every value", () => {
  assert.deepEqual(axisTicks(0, 46, 5), [0, 10, 20, 30, 40, 50]);
  for (const [low, high] of [[-5.568, 37.971], [33.1, 33.4], [1020.365, 1026.012], [8.179, 8.222], [0, 1.3], [0.2, 0.2], [0, 0], [-9.91, 550]]) {
    const ticks = axisTicks(low, high);
    assert.ok(ticks[0] <= low && ticks[ticks.length - 1] >= high && ticks.length >= 2 && ticks.length <= 7, `${low} ${high}: ${ticks}`);
    assert.ok(ticks.every((v, i) => !i || v > ticks[i - 1]));
  }
});

test("lines break at missing values and at months without a cast", () => {
  assert.deepEqual(runs([1, 2, null, 3, null], (v) => v != null), [[1, 2], [3]]);
  assert.deepEqual(runs(["2024-01-18", "2024-02-21", "2024-04-01"], () => true, skipsMonth), [["2024-01-18", "2024-02-21"], ["2024-04-01"]]);
  assert.equal(skipsMonth("2025-01-02", "2024-12-30"), false);
});

test("a unit the files don't state is said, not guessed", () => {
  assert.equal(measureLabel({ id: "salinity", unit: null }, "en"), "Salinity (unit not stated)");
  assert.equal(measureLabel({ id: "salinity", unit: null }, "ja"), "塩分（単位の記載なし）");
  assert.equal(measureLabel({ id: "pH", unit: null }, "en"), "pH");
  assert.equal(withUnit(7.5561, { id: "do_mg_l", unit: "mg/L" }, "en"), "7.556 mg/L");
  assert.equal(withUnit(null, { id: "do_mg_l", unit: "mg/L" }, "en"), "—");
  assert.equal(depthRange(0, 11.5, "en"), "0–11.5 m");
  assert.equal(areaName("Onagawa", "ja"), "女川"); assert.equal(areaName("Elsewhere", "ja"), "Elsewhere");
});

test("the earlier and later casts of the chosen one", () => {
  const casts = [{ id: "a" }, { id: "b" }];
  assert.deepEqual(neighbours(casts, "a"), { previous: null, next: "b" });
  assert.deepEqual(neighbours(casts, "b"), { previous: "a", next: null });
  assert.deepEqual(neighbours(casts, "x"), { previous: null, next: null });
});

test("parsers reject responses of the wrong shape or for another page", () => {
  const row = { id: "A:s1", area: "A", station: "s1", casts: 1, measures: [{ id: "salinity", unit: null, casts: 1 }] };
  const origin = { limits: [], sources: [] };
  assert.equal(parseStations({ coverage: {}, stations: [row], ...origin }).stations.length, 1);
  assert.throws(() => parseStations({ coverage: {}, stations: [{ ...row, casts: -1 }], ...origin }));
  const page = { ...row, ...origin, cast_list: [{ id: "c", date: "2024-01-01" }], near_surface: { depth_m: 2, series: { salinity: [] } } };
  assert.equal(parseStation(page, "A:s1").id, "A:s1");
  assert.throws(() => parseStation(page, "A:s2"));
  assert.throws(() => parseStation({ ...page, near_surface: { depth_m: 2, series: {} } }, "A:s1"));
  const cast = { station: "A:s1", id: "c", date: "2024-01-01", depth: [0, 1], measures: [{ id: "salinity", unit: null, values: [33, null] }] };
  assert.equal(parseCast(cast, "A:s1", "c").depth.length, 2);
  assert.throws(() => parseCast(cast, "A:s1", "d"));
  assert.throws(() => parseCast({ ...cast, measures: [{ id: "salinity", unit: null, values: [33] }] }, "A:s1", "c"));
});

test("one of the person's stations beside OCEAN's is part of the address, by key and never by name", () => {
  const mine = `my:${"a".repeat(32)}:${"b".repeat(16)}`, cast = "c".repeat(16);
  assert.deepEqual(mode(stationUrl("Onagawa:s1", null, "salinity", mine, cast)), { kind: "ctd-station", id: "Onagawa:s1", cast: null, measure: "salinity", beside: mine, besideCast: cast });
  assert.deepEqual(mode(stationUrl(mine, cast)), { kind: "ctd-station", id: mine, cast, measure: null, beside: null, besideCast: null });
  for (const wrong of ["My bay", "my:1:2", "Onagawa:s2"]) assert.deepEqual(mode(stationUrl("A:s1", null, null, wrong, cast)), { kind: "ctd-station", id: "A:s1", cast: null, measure: null, beside: null, besideCast: null });
});

test("two measurements share a scale only when both units are stated and the same", () => {
  const ocean = (id: string, unit: string | null) => ({ id, unit }), own = [{ id: "temperature", unit: "°C" }, { id: "salinity", unit: "PSU" }, { id: "oxygen", unit: "mL/L" }, { id: "ph", unit: null }];
  assert.deepEqual(counterpart(ocean("temperature_c", "°C"), own), { measure: own[0], comparable: true, why: null });
  assert.deepEqual(counterpart(ocean("salinity", null), own), { measure: own[1], comparable: false, why: "unstated" });
  assert.deepEqual(counterpart(ocean("do_mg_l", "mg/L"), own), { measure: own[2], comparable: false, why: "different" });
  assert.equal(counterpart(ocean("pH", null), own)?.why, "ph");
  assert.equal(counterpart(ocean("turbidity", null), own), null);
  // A share of saturation is never set against an amount.
  assert.equal(counterpart(ocean("do_percent", "%"), own), null);
  const share = [{ id: "oxygen", unit: "%" }];
  assert.equal(counterpart(ocean("do_percent", "%"), share)?.comparable, true); assert.equal(counterpart(ocean("do_mg_l", "mg/L"), share), null);
});

test("shared ranges skip missing values, and years on a long axis stay readable", () => {
  assert.deepEqual(rangeOf([3, null], [1], []), { low: 1, high: 3 }); assert.equal(rangeOf([null], []), null);
  assert.deepEqual(yearMarks(Date.UTC(2023, 5), Date.UTC(2025, 5)), [2024, 2025]); assert.deepEqual(yearMarks(Date.UTC(2024, 5), Date.UTC(2024, 7)), []);
  assert.deepEqual(yearMarks(Date.UTC(1960, 5), Date.UTC(2024, 5)), [1970, 1980, 1990, 2000, 2010, 2020]);
});
