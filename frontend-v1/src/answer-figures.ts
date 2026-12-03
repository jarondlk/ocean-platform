/** Charts and maps attached to chat answers. The server builds them from tool results; this checks their shape, labels them and keeps saved chats small. */
import type { Locale } from "./model.ts";
import { monthName, percent, say } from "./edna-model.ts";

export type ShareFigure = { kind: "share"; by: "year" | "month" | "season" | "sst"; taxon: string; split_at_c?: number | null;
  columns: { key: string; samples: number; detected: number }[] };
export type MapFigure = { kind: "map"; taxon?: string | null; points: { label: string; lat: number; lon: number; samples: number; detected?: number | null }[] };
export type SstFigure = { kind: "sst"; area: string; by: "month" | "year"; points: { period: string; mean_c: number; min_c?: number | null; max_c?: number | null }[] };
export type AnswerFigure = ShareFigure | MapFigure | SstFigure;

export const MAX_FIGURES = 3;
const object = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const text = (v: unknown, max: number) => typeof v === "string" && v.length <= max;
const count = (v: unknown) => typeof v === "number" && Number.isInteger(v) && v >= 0;
const real = (v: unknown) => typeof v === "number" && Number.isFinite(v);
const optionalReal = (v: unknown) => v == null || real(v);

function figure(v: unknown): AnswerFigure | null {
  if (!object(v)) return null;
  if (v.kind === "share" && ["year", "month", "season", "sst"].includes(v.by as string) && text(v.taxon, 160) && optionalReal(v.split_at_c)
    && Array.isArray(v.columns) && v.columns.length <= 60
    && v.columns.every((c) => object(c) && text(c.key, 40) && count(c.samples) && count(c.detected) && (c.detected as number) <= (c.samples as number))) return v as ShareFigure;
  if (v.kind === "map" && (v.taxon == null || text(v.taxon, 160)) && Array.isArray(v.points) && v.points.length <= 150
    && v.points.every((p) => object(p) && text(p.label, 120) && real(p.lat) && Math.abs(p.lat as number) <= 90 && real(p.lon) && Math.abs(p.lon as number) <= 180
      && count(p.samples) && (p.detected == null || count(p.detected)))) return v as MapFigure;
  if (v.kind === "sst" && text(v.area, 80) && (v.by === "month" || v.by === "year") && Array.isArray(v.points) && v.points.length <= 120
    && v.points.every((p) => object(p) && typeof p.period === "string" && /^\d{4}(-\d{2})?$/.test(p.period) && real(p.mean_c) && optionalReal(p.min_c) && optionalReal(p.max_c))) return v as SstFigure;
  return null;
}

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

export function figureTitle(figure: AnswerFigure, locale: Locale): string {
  if (figure.kind === "share") {
    const by: Record<ShareFigure["by"], [string, string]> = { year: ["by year", "年別"], month: ["by calendar month", "月別"], season: ["by season", "季節別"], sst: ["in cooler and warmer water", "低水温・高水温別"] };
    return say(locale, `Share of samples with ${figure.taxon}, ${by[figure.by][0]}`, `${figure.taxon}が検出されたサンプルの割合（${by[figure.by][1]}）`);
  }
  if (figure.kind === "map") return figure.taxon
    ? say(locale, `Where ${figure.taxon} was looked for and found`, `${figure.taxon}を調べた地点と検出された地点`)
    : say(locale, "Where these samples were taken", "これらのサンプルの採水地点");
  return say(locale, `Mean satellite sea-surface temperature at ${figure.area}, by ${figure.by}`, `${figure.area}の衛星海面水温の平均（${figure.by === "month" ? "月別" : "年別"}）`);
}

export function pointLabel(point: MapFigure["points"][number], locale: Locale): string {
  if (point.detected == null) return say(locale, `${point.label}: ${point.samples} samples`, `${point.label}：${point.samples} サンプル`);
  const share = percent(point.samples ? point.detected / point.samples : null, locale);
  return say(locale, `${point.label}: found in ${point.detected} of ${point.samples} samples (${share})`, `${point.label}：${point.samples} サンプル中 ${point.detected} で検出（${share}）`);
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
