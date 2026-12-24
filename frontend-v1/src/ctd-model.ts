/** CTD station pages: response shapes, light validation, addresses, chart scales and wording. */
import type { Locale } from "./model.ts";
import { say, type EdnaSource } from "./edna-model.ts";

/** `unit` is null where the source files do not state one. */
export type CtdMeasure = { id: string; unit: string | null };
export type CtdStationRow = { id: string; area: string; station: string; casts: number; readings: number; first: string | null; last: string | null;
  depth_min: number | null; depth_max: number | null; measures: (CtdMeasure & { casts: number })[] };
type Origin = { limits: string[]; sources: EdnaSource[] };
export type CtdStationList = Origin & { coverage: { casts: number; stations: number; areas: number; first: string | null; last: string | null }; stations: CtdStationRow[] };
export type SurfacePoint = { cast: string; date: string; n: number; median: number | null; min: number | null; max: number | null };
export type CtdStationPage = CtdStationRow & Origin & {
  cast_list: { id: string; date: string; depth_max: number | null; readings: number; measures: string[] }[];
  near_surface: { depth_m: number; series: Record<string, SurfacePoint[]> };
};
/** `depth` and each measurement's `values` run in the order the readings were recorded. */
export type CtdCast = { station: string; id: string; date: string; readings: number; one_way: boolean; depth: (number | null)[];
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
const ID = /^[^\u0000-\u001f<>]{1,120}$/u, MEASURE = /^[A-Za-z0-9_]{1,40}$/;
export type CtdMode = { kind: "ctd-stations" } | { kind: "ctd-station"; id: string; cast: string | null; measure: string | null };
export const stationsUrl = () => "/?view=catalogue&ctd=stations";
export function stationUrl(id: string, cast?: string | null, measure?: string | null): string {
  return `/?view=catalogue&ctdstation=${encodeURIComponent(id)}${cast ? `&cast=${encodeURIComponent(cast)}` : ""}${measure ? `&measure=${encodeURIComponent(measure)}` : ""}`;
}
export function ctdMode(query: URLSearchParams): CtdMode | null {
  const id = query.get("ctdstation"), cast = query.get("cast"), measure = query.get("measure");
  if (id && ID.test(id)) return { kind: "ctd-station", id, cast: cast && ID.test(cast) ? cast : null, measure: measure && MEASURE.test(measure) ? measure : null };
  return query.get("ctd") === "stations" ? { kind: "ctd-stations" } : null;
}

const AREAS_JA: Record<string, string> = { Ishinomaki: "石巻", Mutsu: "むつ", Onagawa: "女川" };
export const areaName = (area: string, locale: Locale) => locale === "ja" ? AREAS_JA[area] ?? area : area;
const MEASURES: Record<string, [string, string]> = {
  temperature_c: ["Water temperature", "水温"], salinity: ["Salinity", "塩分"], do_percent: ["Dissolved oxygen (saturation)", "溶存酸素（飽和度）"],
  do_mg_l: ["Dissolved oxygen (concentration)", "溶存酸素（濃度）"], chl_a: ["Chlorophyll a", "クロロフィルa"], turbidity: ["Turbidity", "濁度"],
  sigma_t: ["Sigma-t (density anomaly)", "シグマt（密度偏差）"], density: ["Density", "密度"], pH: ["pH", "pH"],
};
export function measureName(id: string, locale: Locale): string { const [en, ja] = MEASURES[id] ?? [id, id]; return say(locale, en, ja); }
/** pH has no unit; for the rest a missing unit is said, not guessed. */
export function unitNote(measure: CtdMeasure, locale: Locale): string {
  return measure.unit ?? (measure.id === "pH" ? "" : say(locale, "unit not stated", "単位の記載なし"));
}
export function measureLabel(measure: CtdMeasure, locale: Locale): string {
  const note = unitNote(measure, locale);
  return note ? say(locale, `${measureName(measure.id, locale)} (${note})`, `${measureName(measure.id, locale)}（${note}）`) : measureName(measure.id, locale);
}
export function reading(value: number | null, locale: Locale): string {
  return value == null ? "—" : value.toLocaleString(locale === "en" ? "en-US" : "ja-JP", { maximumFractionDigits: 3 });
}
export function withUnit(value: number | null, measure: CtdMeasure, locale: Locale): string {
  return value == null || !measure.unit ? reading(value, locale) : `${reading(value, locale)}${measure.unit === "%" ? "" : " "}${measure.unit}`;
}
export function depthRange(low: number | null, high: number | null, locale: Locale): string {
  return low == null || high == null ? "—" : `${reading(low, locale)}–${reading(high, locale)} m`;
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
