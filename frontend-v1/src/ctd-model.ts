/** CTD station pages: response shapes, light validation, addresses, chart scales and wording. */
import type { Locale } from "./model.ts";
import { decimals, parseMySite, say, type EdnaSource } from "./edna-model.ts";

/** `unit` is null where the source files do not state one. */
export type CtdMeasure = { id: string; unit: string | null };
export type CtdStationRow = { id: string; area: string; station: string; casts: number; readings: number; first: string | null; last: string | null;
  depth_min: number | null; depth_max: number | null; measures: (CtdMeasure & { casts: number })[] };
type Origin = { limits: string[]; sources: EdnaSource[] };
export type CtdStationList = Origin & { coverage: { casts: number; stations: number; areas: number; first: string | null; last: string | null }; stations: CtdStationRow[] };
export type SurfacePoint = { cast: string; date: string; n: number; median: number | null; min: number | null; max: number | null };
/** A person's own station: `key` stands for its name, which never goes into an address. */
export type OwnStationRow = { dataset: string; dataset_name: string; key: string; station: string; casts: number };
export type CtdStationPage = CtdStationRow & Origin & {
  /** Only on a page made from the person's own dataset. */
  own?: { dataset: string; name: string; method: string; collectedBy: string };
  lat?: number | null; lon?: number | null;
  cast_list: { id: string; /** As written in the person's file; OCEAN's casts are named by their id. */ label?: string; date: string; depth_max: number | null; readings: number; measures: string[] }[];
  near_surface: { depth_m: number; series: Record<string, SurfacePoint[]> };
};
/** `depth` and each measurement's `values` run in the order the readings were recorded. */
export type CtdCast = { station: string; id: string; date: string; readings: number; one_way: boolean; /** Only each nth reading is given, for a person's cast with more than a chart can show. */ every?: number; depth: (number | null)[];
  measures: (CtdMeasure & { readings: number; values: (number | null)[] })[] };

const object = (value: unknown): value is Record<string, any> => typeof value === "object" && value !== null && !Array.isArray(value);
const count = (value: unknown) => typeof value === "number" && Number.isInteger(value) && value >= 0;
const numbers = (value: unknown, length: number) => Array.isArray(value) && value.length === length && value.every((v) => v === null || (typeof v === "number" && Number.isFinite(v)));
function invalid(): never { throw new Error("invalid CTD response"); }
const isStation = (s: unknown) => object(s) && typeof s.id === "string" && typeof s.area === "string" && typeof s.station === "string" && count(s.casts)
  && Array.isArray(s.measures) && s.measures.every((m: unknown) => object(m) && typeof m.id === "string" && count(m.casts));
const hasOrigin = (v: Record<string, any>) => Array.isArray(v.limits) && Array.isArray(v.sources);

export function parseStations(raw: unknown): CtdStationList {
  if (!object(raw) || !object(raw.coverage) || !hasOrigin(raw) || !Array.isArray(raw.stations) || !raw.stations.every(isStation)) invalid();
  return raw as never;
}
export function parseStation(raw: unknown, id: string): CtdStationPage {
  if (!object(raw) || raw.id !== id || !isStation(raw) || !hasOrigin(raw) || !Array.isArray(raw.cast_list) || !raw.cast_list.length
    || !raw.cast_list.every((c: unknown) => object(c) && typeof c.id === "string" && typeof c.date === "string")
    || !object(raw.near_surface) || !object(raw.near_surface.series)
    || !raw.measures.every((m: CtdMeasure) => Array.isArray(raw.near_surface.series[m.id]))) invalid();
  return raw as never;
}
export function parseCast(raw: unknown, station: string, id: string): CtdCast {
  if (!object(raw) || raw.station !== station || raw.id !== id || typeof raw.date !== "string" || !Array.isArray(raw.depth) || !numbers(raw.depth, raw.depth.length)
    || !Array.isArray(raw.measures) || !raw.measures.every((m: unknown) => object(m) && typeof m.id === "string" && numbers(m.values, raw.depth.length))) invalid();
  return raw as never;
}

/** Addresses. A chosen cast and measurement are part of them, so a view can be shared. */
const ID = /^[^\u0000-\u001f<>]{1,120}$/u, MEASURE = /^[A-Za-z0-9_]{1,40}$/, KEY = /^[0-9a-f]{16}$/;
export type CtdMode = { kind: "ctd-stations" } | { kind: "ctd-station"; id: string; cast: string | null; measure: string | null;
  /** One of the person's stations to show beside this one, and its cast. */ beside: string | null; besideCast: string | null };
export const stationsUrl = () => "/?view=catalogue&ctd=stations";
export function stationUrl(id: string, cast?: string | null, measure?: string | null, beside?: string | null, besideCast?: string | null): string {
  return `/?view=catalogue&ctdstation=${encodeURIComponent(id)}${cast ? `&cast=${encodeURIComponent(cast)}` : ""}${measure ? `&measure=${encodeURIComponent(measure)}` : ""}${beside ? `&beside=${encodeURIComponent(beside)}${besideCast ? `&besidecast=${encodeURIComponent(besideCast)}` : ""}` : ""}`;
}
export function ctdMode(query: URLSearchParams): CtdMode | null {
  const id = query.get("ctdstation"), cast = query.get("cast"), measure = query.get("measure");
  const beside = query.get("beside"), besideCast = query.get("besidecast"), hasBeside = !!beside && parseMySite(beside) !== null;
  if (id && ID.test(id)) return { kind: "ctd-station", id, cast: cast && ID.test(cast) ? cast : null, measure: measure && MEASURE.test(measure) ? measure : null,
    beside: hasBeside ? beside : null, besideCast: hasBeside && besideCast && KEY.test(besideCast) ? besideCast : null };
  return query.get("ctd") === "stations" ? { kind: "ctd-stations" } : null;
}

const AREAS_JA: Record<string, string> = { Ishinomaki: "石巻", Mutsu: "むつ", Onagawa: "女川" };
export const areaName = (area: string, locale: Locale) => locale === "ja" ? AREAS_JA[area] ?? area : area;
const MEASURES: Record<string, [string, string]> = {
  temperature_c: ["Water temperature", "水温"], salinity: ["Salinity", "塩分"], do_percent: ["Dissolved oxygen (saturation)", "溶存酸素（飽和度）"],
  do_mg_l: ["Dissolved oxygen (concentration)", "溶存酸素（濃度）"], chl_a: ["Chlorophyll a", "クロロフィルa"], turbidity: ["Turbidity", "濁度"],
  // The names in a person's own dataset. Its oxygen can be in any unit, which stands beside the name.
  temperature: ["Water temperature", "水温"], oxygen: ["Dissolved oxygen", "溶存酸素"], oxygen_saturation: ["Dissolved oxygen (saturation)", "溶存酸素（飽和度）"],
  chlorophyll: ["Chlorophyll a", "クロロフィルa"], ph: ["pH", "pH"],
  sigma_t: ["Sigma-t (density anomaly)", "シグマt（密度偏差）"], density: ["Density", "密度"], pH: ["pH", "pH"],
};
export function measureName(id: string, locale: Locale): string { const [en, ja] = MEASURES[id] ?? [id, id]; return say(locale, en, ja); }
/** pH has no unit; for the rest a missing unit is said, not guessed. */
export function unitNote(measure: CtdMeasure, locale: Locale): string {
  return measure.unit ?? (measure.id.toLowerCase() === "ph" ? "" : say(locale, "unit not stated", "単位の記載なし"));
}
export function measureLabel(measure: CtdMeasure, locale: Locale): string {
  const note = unitNote(measure, locale);
  return note ? say(locale, `${measureName(measure.id, locale)} (${note})`, `${measureName(measure.id, locale)}（${note}）`) : measureName(measure.id, locale);
}
export function reading(value: number | null, locale: Locale, unit?: string | null): string {
  return value == null ? "—" : value.toLocaleString(locale === "en" ? "en-US" : "ja-JP", { maximumFractionDigits: decimals(unit) });
}
export function withUnit(value: number | null, measure: CtdMeasure, locale: Locale): string {
  return value == null || !measure.unit ? reading(value, locale) : `${reading(value, locale, measure.unit)}${measure.unit === "%" ? "" : " "}${measure.unit}`;
}
export function depthRange(low: number | null, high: number | null, locale: Locale): string {
  return low == null || high == null ? "—" : `${reading(low, locale)}–${reading(high, locale)} m`;
}

/** The same quantity in a person's own dataset, and whether the two may share one scale: only when both units are stated and equal.
 * `why` says what stands against it. pH has no unit to compare, and is measured on more than one scale. */
export type Counterpart = { measure: CtdMeasure; comparable: boolean; why: "unstated" | "different" | "ph" | null };
const SAME: Record<string, readonly string[]> = { temperature_c: ["temperature"], do_percent: ["oxygen_saturation", "oxygen"], do_mg_l: ["oxygen"], chl_a: ["chlorophyll"], pH: ["ph"] };
export function counterpart<T extends CtdMeasure>(ocean: CtdMeasure, own: readonly T[]): (Counterpart & { measure: T }) | null {
  const found = (SAME[ocean.id] ?? [ocean.id]).flatMap((id) => own.filter((m) => m.id === id))
    // Oxygen as a share of saturation and as an amount are different quantities, whatever the column was called.
    .filter((m) => m.id !== "oxygen" || (ocean.id === "do_percent") === (m.unit === "%"));
  if (!found.length) return null;
  const measure = found[0], why = ocean.id === "pH" ? "ph" : ocean.unit === null || measure.unit === null ? "unstated" : ocean.unit !== measure.unit ? "different" : null;
  return { measure, comparable: why === null, why };
}

/** Lowest and highest of several lists of values, for charts that share a scale. Null when there is nothing to show. */
export type Range = { low: number; high: number };
export function rangeOf(...lists: readonly (readonly (number | null)[])[]): Range | null {
  let low = Infinity, high = -Infinity;
  for (const list of lists) for (const v of list) if (v !== null) { low = Math.min(low, v); high = Math.max(high, v); }
  return low <= high ? { low, high } : null;
}

/** 1 January of the years to mark on a time axis: every year, or fewer when they would run into each other. */
export function yearMarks(first: number, last: number, most = 7): number[] {
  const from = new Date(first).getUTCFullYear() + 1, to = new Date(last).getUTCFullYear(), count = to - from + 1;
  const step = [1, 2, 5, 10, 20, 50, 100].find((n) => count / n <= most) ?? 200;
  return Array.from({ length: Math.max(0, count) }, (_, i) => from + i).filter((year) => step === 1 || year % step === 0);
}

/** Round axis steps that cover every value: the first tick is at or below the lowest, the last at or above the highest. */
export function axisTicks(low: number, high: number, about = 4): number[] {
  if (high <= low) { const pad = Math.abs(low) * 0.01 || 1; low -= pad; high += pad; }
  const raw = (high - low) / about, power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((n) => n * power).find((n) => n >= raw * 0.999)!;
  const digits = Math.max(0, -Math.floor(Math.log10(step)));
  const first = Math.floor(low / step + 1e-9), last = Math.ceil(high / step - 1e-9);
  return Array.from({ length: last - first + 1 }, (_, i) => Number(((first + i) * step).toFixed(digits)));
}

/** Runs of consecutive readings; a missing value, or `breakBefore`, ends a run so the line has a gap there. */
export function runs<T>(items: readonly T[], present: (item: T) => boolean, breakBefore?: (item: T, previous: T) => boolean): T[][] {
  const out: T[][] = [];
  let run: T[] = [];
  for (const item of items) {
    if (run.length && (!present(item) || breakBefore?.(item, run[run.length - 1]))) { out.push(run); run = []; }
    if (present(item)) run.push(item);
  }
  if (run.length) out.push(run);
  return out;
}
/** True when at least one whole calendar month lies between two days. */
export function skipsMonth(later: string, earlier: string): boolean {
  const month = (day: string) => Number(day.slice(0, 4)) * 12 + Number(day.slice(5, 7));
  return month(later) - month(earlier) > 1;
}
export function neighbours(casts: readonly { id: string }[], id: string): { previous: string | null; next: string | null } {
  const at = casts.findIndex((c) => c.id === id);
  return { previous: at > 0 ? casts[at - 1].id : null, next: at >= 0 && at < casts.length - 1 ? casts[at + 1].id : null };
}
