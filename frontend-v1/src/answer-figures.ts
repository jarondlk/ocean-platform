/** Charts and maps attached to chat answers. The server builds them from tool results; this checks their shape, labels them and keeps saved chats small. */
import type { Locale } from "./model.ts";
import { decimals, monthName, percent, say } from "./edna-model.ts";
import { measurementName } from "./my-data.ts";

export type ShareFigure = { kind: "share"; by: "year" | "month" | "season" | "sst"; taxon: string; split_at_c?: number | null;
  columns: { key: string; samples: number; detected: number }[] };
/** The taxa found in the most samples, most first; `samples` is how many were examined. */
export type TopFigure = { kind: "top"; place?: string | null; samples: number; taxa: { taxon: string; rank?: string | null; detected: number }[];
  /** How the samples were chosen, when by date. */ years?: number[] | null; months?: number[] | null; date_from?: string | null; date_to?: string | null };
export type MapFigure = { kind: "map"; taxon?: string | null; points: { label: string; lat: number; lon: number; samples: number; detected?: number | null }[] };
export type SstFigure = { kind: "sst"; area: string; by: "month" | "year"; points: { period: string; mean_c: number; min_c?: number | null; max_c?: number | null }[] };
type Counted = { samples: number; detected: number };
/** One of the person's own sites beside OCEAN's samples near it: two shares, never one number. */
export type CompareFigure = { kind: "compare"; taxon: string; site: string; radius_km: number; months?: number[] | null; yours: Counted; ocean: Counted };
/** One measurement of the person's own casts in each 5 m of depth ("0-5") or month ("2024-06"). `n`: readings in the group. */
export type CtdFigure = { kind: "ctd"; by: "depth" | "month"; variable: string; unit?: string | null; station?: string | null; depth_max_m?: number | null;
  casts: number; stations: number; first: string; last: string; groups: { key: string; n: number; mean: number; min: number; max: number }[] };
/** A chart from one of the person's own datasets. `not_shown`: their sites that are not on the map. */
export type OwnFigure = { kind: "own"; dataset: string; not_shown?: number; figure: ShareFigure | TopFigure | MapFigure | CompareFigure | CtdFigure };
export type AnswerFigure = ShareFigure | TopFigure | MapFigure | SstFigure | OwnFigure;

/** A chart from a newer release: kept with the chat as it is, never drawn. The API accepts the same (api/chat_store_routes.py). */
export type LaterFigure = { kind: string; [field: string]: unknown };
export type StoredFigure = AnswerFigure | LaterFigure;

export const MAX_FIGURES = 3;
const object = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const text = (v: unknown, max: number) => typeof v === "string" && v.length <= max;
const count = (v: unknown) => typeof v === "number" && Number.isInteger(v) && v >= 0;
const real = (v: unknown) => typeof v === "number" && Number.isFinite(v);
const counted = (v: unknown) => object(v) && count(v.samples) && count(v.detected) && (v.detected as number) <= (v.samples as number);
const optionalReal = (v: unknown) => v == null || real(v);
const day = (v: unknown) => typeof v === "string" && /^\d{4}-\d{2}-\d{2}$/.test(v);
const within = (v: unknown, max: number, low: number, high: number) => v == null || Array.isArray(v) && v.length <= max && v.every((n) => count(n) && n >= low && n <= high);

function isCtd(v: Record<string, unknown>): boolean {
  const key = v.by === "depth" ? /^\d{1,5}-\d{1,5}$/ : v.by === "month" ? /^\d{4}-(0[1-9]|1[0-2])$/ : null;
  return !!key && text(v.variable, 40) && (v.unit == null || text(v.unit, 20)) && (v.station == null || text(v.station, 120)) && optionalReal(v.depth_max_m)
    && count(v.casts) && count(v.stations) && day(v.first) && day(v.last) && Array.isArray(v.groups) && v.groups.length >= 2 && v.groups.length <= 120
    && v.groups.every((g) => object(g) && typeof g.key === "string" && key.test(g.key) && (v.by === "month" || Number(g.key.split("-")[0]) < Number(g.key.split("-")[1])) && count(g.n) && real(g.mean) && real(g.min) && real(g.max) && (g.min as number) <= (g.max as number));
}

function figure(v: unknown): AnswerFigure | null {
  if (!object(v)) return null;
  if (v.kind === "share" && ["year", "month", "season", "sst"].includes(v.by as string) && text(v.taxon, 160) && optionalReal(v.split_at_c)
    && Array.isArray(v.columns) && v.columns.length <= 60
    && v.columns.every((c) => object(c) && text(c.key, 40) && count(c.samples) && count(c.detected) && (c.detected as number) <= (c.samples as number))) return v as ShareFigure;
  if (v.kind === "top" && (v.place == null || text(v.place, 80)) && within(v.years, 30, 1900, 2100) && within(v.months, 12, 1, 12) && (v.date_from == null || day(v.date_from)) && (v.date_to == null || day(v.date_to)) && count(v.samples) && Array.isArray(v.taxa) && v.taxa.length >= 2 && v.taxa.length <= 10
    && v.taxa.every((t) => object(t) && text(t.taxon, 160) && (t.rank == null || text(t.rank, 20)) && count(t.detected) && (t.detected as number) >= 1 && (t.detected as number) <= (v.samples as number))) return v as TopFigure;
  if (v.kind === "map" && (v.taxon == null || text(v.taxon, 160)) && Array.isArray(v.points) && v.points.length <= 150
    && v.points.every((p) => object(p) && text(p.label, 120) && real(p.lat) && Math.abs(p.lat as number) <= 90 && real(p.lon) && Math.abs(p.lon as number) <= 180
      && count(p.samples) && (p.detected == null || count(p.detected)))) return v as MapFigure;
  if (v.kind === "sst" && text(v.area, 80) && (v.by === "month" || v.by === "year") && Array.isArray(v.points) && v.points.length <= 120
    && v.points.every((p) => object(p) && typeof p.period === "string" && /^\d{4}(-\d{2})?$/.test(p.period) && real(p.mean_c) && optionalReal(p.min_c) && optionalReal(p.max_c))) return v as SstFigure;
  if (v.kind === "own" && text(v.dataset, 120) && (v.not_shown === undefined || count(v.not_shown)) && object(v.figure)) {
    const inner = v.figure;
    if (inner.kind === "compare") return text(inner.taxon, 160) && text(inner.site, 120) && real(inner.radius_km) && counted(inner.yours) && counted(inner.ocean)
      && (inner.months == null || Array.isArray(inner.months) && inner.months.length <= 12 && inner.months.every((m) => count(m) && m >= 1 && m <= 12)) ? v as OwnFigure : null;
    if (inner.kind === "ctd") return isCtd(inner) ? v as OwnFigure : null;
    return (inner.kind === "share" || inner.kind === "top" || inner.kind === "map") && figure(inner) ? v as OwnFigure : null;
  }
  return null;
}

const KINDS = ["share", "top", "map", "sst", "compare", "ctd", "own"], MAX_LATER = 20_000;
const later = (v: unknown): v is LaterFigure => object(v) && typeof v.kind === "string" && JSON.stringify(v).length <= MAX_LATER && (/^[a-z][a-z0-9_]{0,39}$/.test(v.kind) && !KINDS.includes(v.kind)
  || v.kind === "own" && text(v.dataset, 120) && (v.not_shown === undefined || count(v.not_shown)) && object(v.figure) && v.figure.kind !== "own" && later(v.figure)
    && Object.keys(v).every((key) => ["kind", "dataset", "not_shown", "figure"].includes(key)));

/** What to keep of an answer's figures: those this page can draw and those of a newer release. */
export function keepFigures(value: unknown): StoredFigure[] {
  return Array.isArray(value) ? value.filter((v) => figure(v) !== null || later(v)).slice(0, MAX_FIGURES) : [];
}
/** How many charts of an answer only a newer release can draw. */
export const laterFigures = (value: unknown): number => keepFigures(value).filter((v) => figure(v) === null).length;

/** Figures from an answer or a saved chat; anything malformed is dropped rather than drawn. */
export function parseFigures(value: unknown): AnswerFigure[] {
  return Array.isArray(value) ? value.map(figure).filter((f): f is AnswerFigure => f !== null).slice(0, MAX_FIGURES) : [];
}

const SEASONS: Record<string, [string, string]> = { winter: ["Winter", "冬"], spring: ["Spring", "春"], summer: ["Summer", "夏"], autumn: ["Autumn", "秋"] };

export function columnLabel(figure: ShareFigure, key: string, locale: Locale): string {
  if (figure.by === "month" && /^\d{1,2}$/.test(key)) return monthName(Number(key), locale);
  if (figure.by === "season") return SEASONS[key] ? say(locale, ...SEASONS[key]) : key;
  if (figure.by === "sst") {
    const at = figure.split_at_c, cooler = key === "cooler";
    if (at == null) return cooler ? say(locale, "Cooler", "低水温") : say(locale, "Warmer", "高水温");
    return cooler ? say(locale, `Cooler (< ${at} °C)`, `低水温（${at} °C 未満）`) : say(locale, `Warmer (≥ ${at} °C)`, `高水温（${at} °C 以上）`);
  }
  return key;
}

const several = (n: number, one: string, many: string) => `${n.toLocaleString("en")} ${n === 1 ? one : many}`;
export const ctdNumber = (value: number, unit?: string | null) => value.toLocaleString("en", { maximumFractionDigits: decimals(unit), useGrouping: false });
export const ctdValue = (value: number, unit?: string | null) => `${ctdNumber(value, unit)}${unit ? `${unit === "%" ? "" : " "}${unit}` : ""}`;
export const ctdGroup = (figure: CtdFigure, key: string, locale: Locale) => figure.by === "depth" ? `${key.replace("-", "–")} m`
  : say(locale, `${monthName(Number(key.slice(5)), locale)} ${key.slice(0, 4)}`, `${key.slice(0, 4)}年${Number(key.slice(5))}月`);

/** What the marks are, and which casts the chart covers. */
export function ctdNote(figure: CtdFigure, locale: Locale): string {
  const n = figure.groups.reduce((sum, g) => sum + g.n, 0), days = figure.first === figure.last ? figure.first : say(locale, `${figure.first} to ${figure.last}`, `${figure.first}～${figure.last}`);
  const deep = figure.depth_max_m == null ? "" : say(locale, `, down to ${ctdValue(figure.depth_max_m, "m")}`, `、水深${ctdValue(figure.depth_max_m, "m")}まで`);
  return say(locale, `Dot: mean. Bar: lowest to highest. From ${several(n, "reading", "readings")} in ${several(figure.casts, "cast", "casts")} at ${several(figure.stations, "station", "stations")}, ${days}${deep}.`,
    `点は平均、帯は最小から最大までの範囲。${figure.stations.toLocaleString("en")}観測点・${figure.casts.toLocaleString("en")}回の観測の測定値${n.toLocaleString("en")}件（${days}${deep}）。`);
}

/** Which samples a ranking covers: place, years, months and dates, whichever were asked for. */
function topScope(figure: TopFigure, locale: Locale): string {
  const list = (numbers: number[], name: (n: number) => string) => numbers.length > 2 && numbers.every((n, i) => !i || n === numbers[i - 1] + 1)
    ? say(locale, `${name(numbers[0])}–${name(numbers[numbers.length - 1])}`, `${name(numbers[0])}～${name(numbers[numbers.length - 1])}`) : numbers.map(name).join(say(locale, ", ", "・"));
  const { date_from: from, date_to: to } = figure;
  return [figure.place, figure.years?.length && list(figure.years, (n) => say(locale, String(n), `${n}年`)), figure.months?.length && list(figure.months, (n) => monthName(n, locale)),
    from && to ? say(locale, `${from} to ${to}`, `${from}～${to}`) : from ? say(locale, `from ${from}`, `${from}以降`) : to && say(locale, `until ${to}`, `${to}まで`)].filter(Boolean).join(say(locale, ", ", "、"));
}

export function figureTitle(figure: AnswerFigure | CompareFigure | CtdFigure, locale: Locale): string {
  if (figure.kind === "own") return figureTitle(figure.figure, locale);
  if (figure.kind === "ctd") {
    const name = measurementName(figure.variable, locale), what = figure.unit ? say(locale, `${name} (${figure.unit})`, `${name}（${figure.unit}）`) : name;
    return figure.by === "depth" ? say(locale, `${what} by depth${figure.station ? ` at ${figure.station}` : ""}`, `${figure.station ? `${figure.station}の` : ""}水深別の${what}`)
      : say(locale, `${what} by month${figure.station ? ` at ${figure.station}` : ""}`, `${figure.station ? `${figure.station}の` : ""}月別の${what}`);
  }
  if (figure.kind === "compare") return say(locale, `Share of samples with ${figure.taxon}: ${figure.site} and OCEAN's sites nearby`, `${figure.taxon}が検出された試料の割合：${figure.site}と近くのOCEANの地点`);
  if (figure.kind === "share") {
    const by: Record<ShareFigure["by"], [string, string]> = { year: ["by year", "年別"], month: ["by calendar month", "月別"], season: ["by season", "季節別"], sst: ["in cooler and warmer water", "低水温・高水温別"] };
    return say(locale, `Share of samples with ${figure.taxon}, ${by[figure.by][0]}`, `${figure.taxon}が検出された試料の割合（${by[figure.by][1]}）`);
  }
  if (figure.kind === "top") {
    const scope = topScope(figure, locale), n = figure.taxa.length;
    return say(locale, `The ${n} taxa found in the most samples${scope && `: ${scope}`}`, `検出された試料が多い上位${n}分類群${scope && `：${scope}`}`);
  }
  if (figure.kind === "map") return figure.taxon
    ? say(locale, `Where ${figure.taxon} was looked for and found`, `${figure.taxon}を調べた地点と検出された地点`)
    : say(locale, "Where these samples were taken", "これらの試料の採水地点");
  return say(locale, `Mean satellite sea-surface temperature at ${figure.area}, by ${figure.by}`, `${figure.area}の衛星海面水温の平均（${figure.by === "month" ? "月別" : "年別"}）`);
}

export function pointLabel(point: MapFigure["points"][number], locale: Locale): string {
  if (point.detected == null) return say(locale, `${point.label}: ${point.samples} samples`, `${point.label}：${point.samples} 試料`);
  const share = percent(point.samples ? point.detected / point.samples : null, locale);
  return say(locale, `${point.label}: found in ${point.detected} of ${point.samples} samples (${share})`, `${point.label}：${point.samples} 試料中 ${point.detected} で検出（${share}）`);
}

/** Sites at one position share a point labelled "Asamushi +2"; so do OCEAN's sites near each other, where a map would hold too many (assistant/figures.py). */
export const joinedNote = (figure: MapFigure, locale: Locale, own = false): string => !figure.points.some((p) => / \+\d+$/.test(p.label)) ? ""
  : own ? say(locale, "“+2” after a name means that the circle also holds two more sites at the same position.", "名前の後の「+2」は、同じ位置の2地点も同じ円にまとめていることを示します。")
    : say(locale, "“+2” after a name means that the circle also holds two more sites, at the same position or up to about 40 km apart.", "名前の後の「+2」は、同じ位置または約40 km以内にある2地点も同じ円にまとめていることを示します。");
/** A ranking of the samples of several sites names the first of them. */
export const placeNote = (figure: TopFigure, locale: Locale): string => / \+\d+$/.test(figure.place ?? "")
  ? say(locale, "“+2” after a site's name means that samples of two more sites are included.", "地点名の後の「+2」は、ほかの2地点の試料も含むことを示します。") : "";

export const oceanNearby = (figure: CompareFigure, locale: Locale) => say(locale, `OCEAN, within ${figure.radius_km} km`, `OCEAN（${figure.radius_km} km以内）`);

/** What a comparison leaves open: the months on OCEAN's side, and that the two surveys may differ. */
export function compareNote(figure: CompareFigure, locale: Locale): string {
  const months = figure.months?.map((m) => monthName(m, locale)).join(say(locale, ", ", "・"));
  return say(locale, `OCEAN's samples are from ${months || "all months"}. The two may have been sampled differently, so a difference can come from method, season or effort.`,
    `OCEANの試料は${months || "全ての月"}のものです。採水や分析の条件が異なる場合があり、差は方法・季節・調査量の違いによる可能性があります。`);
}

/** Middle of the period, so monthly means sit inside their month on a time axis. */
export const periodDate = (period: string) => period.length === 4 ? `${period}-07-01` : `${period}-15`;

/** Saved chats have a size limit on the server; drop figures from the oldest answers first until the messages fit. */
export function withinBudget<M extends { figures?: unknown }>(messages: M[], budget = 500_000): M[] {
  const out = messages.map((m) => ({ ...m }));
  let size = JSON.stringify(out).length;
  for (const m of out) {
    if (size <= budget) break;
    if (m.figures === undefined) continue;
    size -= JSON.stringify(m.figures).length + `,"figures":`.length;
    delete m.figures;
  }
  return out;
}
