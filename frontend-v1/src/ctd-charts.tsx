"use client";
/** Charts for the CTD station pages: one measurement each, on one scale. Each also gives its numbers as a table to open. */
import { memo, useMemo, useState, type PointerEvent } from "react";
import type { Locale } from "./model";
import { Numbers } from "./edna-charts";
import { decimals, formatDay, say } from "./edna-model";
import { useWidth } from "./page-hooks";
import { axisTicks, measureLabel, reading, runs, skipsMonth, withUnit, yearMarks, type CtdCast, type SurfacePoint, type CtdMeasure, type Range } from "./ctd-model";
import "./edna.css";
import "./ctd.css";

const path = (points: [number, number][]) => points.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");

function useHover<T>(items: readonly T[], width: number, height: number, distance: (item: T, x: number, y: number) => number) {
  const [hover, setHover] = useState<T | null>(null);
  return { hover, handlers: {
    onPointerLeave: () => setHover(null),
    onPointerMove: (event: PointerEvent<SVGSVGElement>) => {
      const box = event.currentTarget.getBoundingClientRect();
      const x = ((event.clientX - box.left) / box.width) * width, y = ((event.clientY - box.top) / box.height) * height;
      let best: T | null = null, least = Infinity;
      for (const item of items) { const d = distance(item, x, y); if (d < least) { least = d; best = item; } }
      setHover(best);
    },
  } };
}

type Reading = { depth: number; value: number | null };

/** One measurement of one cast against depth, the surface at the top. `deepest` keeps the depth axis the same across a cast's charts;
 * `scale` gives two charts that are compared the same axis of values. */
export const ProfileChart = memo(function ProfileChart({ cast, measure, deepest, scale, locale }: { cast: CtdCast; measure: CtdCast["measures"][number]; deepest: number; scale?: Range | null; locale: Locale }) {
  const rows = useMemo(() => cast.depth.flatMap<Reading>((depth, i) => depth == null ? [] : [{ depth, value: measure.values[i] }]), [cast, measure]);
  const known = useMemo(() => rows.filter((r): r is { depth: number; value: number } => r.value != null), [rows]);
  const [W, ref] = useWidth(220, 480, 300), H = 280, L = 34, R = 26, T = 26, B = 10;
  let low = Infinity, high = -Infinity;
  for (const r of known) { low = Math.min(low, r.value); high = Math.max(high, r.value); }
  const across = known.length ? axisTicks(scale?.low ?? low, scale?.high ?? high, decimals(measure.unit) > 3 ? 2 : 3) : [0, 1], down = axisTicks(0, deepest, 5);
  const left = across[0], right = across[across.length - 1], bottom = down[down.length - 1];
  const x = (v: number) => L + ((v - left) / (right - left)) * (W - L - R), y = (d: number) => T + (d / bottom) * (H - T - B);
  const { hover, handlers } = useHover(known, W, H, (r, px, py) => Math.abs(y(r.depth) - py) * 4 + Math.abs(x(r.value) - px));
  const label = measureLabel(measure, locale), missing = rows.length - known.length;
  const title = say(locale, `${label} by depth, ${formatDay(cast.date, locale)}`, `深度別の${label}、${formatDay(cast.date, locale)}`);
  return <figure className="ec-figure ctd-profile" ref={ref}>
    <h3>{label}</h3>
    <svg className="ec-svg" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={say(locale, `${title}: ${withUnit(low, measure, locale)} to ${withUnit(high, measure, locale)}, surface at the top`, `${title}：${withUnit(low, measure, locale)}〜${withUnit(high, measure, locale)}。上が海面`)} {...handlers}>
      {across.map((v) => <g key={v}><line x1={x(v)} x2={x(v)} y1={T} y2={H - B} className="ec-gridline" /><text x={x(v)} y={T - 9} textAnchor="middle" className="ec-tick">{reading(v, locale, measure.unit)}</text></g>)}
      {down.map((d) => <g key={d}><line x1={L} x2={W - R} y1={y(d)} y2={y(d)} className="ec-gridline" /><text x={L - 6} y={y(d) + 4} textAnchor="end" className="ec-tick">{d}</text></g>)}
      <text x={2} y={T - 9} className="ec-tick">m</text>
      {runs(rows, (r) => r.value != null).map((run, i) => run.length === 1 ? <circle key={i} cx={x(run[0].value!)} cy={y(run[0].depth)} r={2.5} className="ctd-dot" />
        : <polyline key={i} className="ctd-line" points={path(run.map((r) => [x(r.value!), y(r.depth)]))} />)}
      {hover && <><line x1={L} x2={W - R} y1={y(hover.depth)} y2={y(hover.depth)} className="ctd-cross" /><circle cx={x(hover.value)} cy={y(hover.depth)} r={4} className="ctd-dot" /></>}
    </svg>
    <figcaption>{hover ? say(locale, `${reading(hover.depth, locale)} m: ${withUnit(hover.value, measure, locale)}`, `${reading(hover.depth, locale)} m：${withUnit(hover.value, measure, locale)}`)
      : say(locale, `${known.length} readings${missing ? `, ${missing} missing` : ""}`, `測定値 ${known.length} 件${missing ? `、欠測 ${missing} 件` : ""}`)}</figcaption>
    <Numbers title={title} locale={locale} head={[say(locale, "Depth (m)", "深度（m）"), label]} rows={rows.map((r) => [reading(r.depth, locale), reading(r.value, locale, measure.unit)])} />
  </figure>;
});

/** The median of one measurement near the surface, one point per cast. The line breaks at a missing value or a month without a cast.
 * `scale` and `time` give charts that stand beside each other the same axes. */
export function SurfaceChart({ points, measure, depth, scale, time, locale }: { points: SurfacePoint[]; measure: CtdMeasure; depth: number; scale?: Range | null; time?: Range | null; locale: Locale }) {
  const known = useMemo(() => points.filter((p) => p.median != null), [points]);
  const [W, ref] = useWidth(280, 860, 640), H = 250, L = 62, R = 12, T = 14, B = 32;
  const label = measureLabel(measure, locale), at = (p: SurfacePoint) => Date.parse(p.date);
  const values = known.map((p) => p.median!), up = values.length ? axisTicks(scale?.low ?? Math.min(...values), scale?.high ?? Math.max(...values)) : [0, 1];
  const t0 = time?.low ?? (points.length ? at(points[0]) : 0), t1 = time?.high ?? (points.length ? at(points[points.length - 1]) : 0);
  const low = up[0], high = up[up.length - 1];
  const x = (t: number) => t1 === t0 ? (L + W - R) / 2 : L + 6 + ((t - t0) / (t1 - t0)) * (W - L - R - 12), y = (v: number) => T + (1 - (v - low) / (high - low)) * (H - T - B);
  const { hover, handlers } = useHover(known, W, H, (p, px) => Math.abs(x(at(p)) - px));
  if (!known.length) return <p className="ch-caption">{say(locale, "No readings near the surface.", "表層付近の測定値はありません。")}</p>;
  const years = yearMarks(t0, t1, Math.floor((W - L - R) / 58));
  const fewest = Math.min(...known.map((p) => p.n)), most = Math.max(...known.map((p) => p.n)), gaps = points.length - known.length;
  const each = fewest === most ? `${most}` : say(locale, `${fewest} to ${most}`, `${fewest}〜${most}`);
  const title = say(locale, `${label}, median of readings from 0 to ${depth} m`, `${label}、深度0〜${depth} mの測定値の中央値`);
  return <figure className="ec-figure ctd-surface" ref={ref}>
    <svg className="ec-svg" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={say(locale, `${title}, ${known.length} casts from ${formatDay(points[0].date, locale)} to ${formatDay(points[points.length - 1].date, locale)}`, `${title}、${formatDay(points[0].date, locale)}〜${formatDay(points[points.length - 1].date, locale)}の${known.length} キャスト`)} {...handlers}>
      {up.map((v) => <g key={v}><line x1={L} x2={W - R} y1={y(v)} y2={y(v)} className="ec-gridline" /><text x={L - 6} y={y(v) + 4} textAnchor="end" className="ec-tick">{reading(v, locale, measure.unit)}</text></g>)}
      {years.map((year) => { const t = Date.UTC(year, 0, 1); return <g key={year}><line x1={x(t)} x2={x(t)} y1={T} y2={H - B} className="ec-gridline" /><text x={x(t)} y={H - 8} textAnchor="middle" className="ec-tick">{say(locale, `Jan ${year}`, `${year}年1月`)}</text></g>; })}
      {!years.length && (t0 === t1 ? [t0] : [t0, t1]).map((t, i) => <text key={i} x={x(t)} y={H - 8} textAnchor={t0 === t1 ? "middle" : i ? "end" : "start"} className="ec-tick">{formatDay(new Date(t).toISOString().slice(0, 10), locale)}</text>)}
      {runs(points, (p) => p.median != null, (p, before) => skipsMonth(p.date, before.date)).map((run, i) => run.length > 1 && <polyline key={i} className="ctd-line" points={path(run.map((p) => [x(at(p)), y(p.median!)]))} />)}
      {known.map((p) => <circle key={p.cast} cx={x(at(p))} cy={y(p.median!)} r={p === hover ? 6 : 4} className="ctd-dot" />)}
    </svg>
    <figcaption className="ctd-readout">{hover ? say(locale, `${formatDay(hover.date, locale)}: ${withUnit(hover.median, measure, locale)} (n = ${hover.n}, from ${reading(hover.min, locale, measure.unit)} to ${reading(hover.max, locale, measure.unit)})`, `${formatDay(hover.date, locale)}：${withUnit(hover.median, measure, locale)}（n = ${hover.n}、${reading(hover.min, locale, measure.unit)}〜${reading(hover.max, locale, measure.unit)}）`)
      : say(locale, `Each point is the median of one cast's readings from 0 to ${depth} m. Casts: ${known.length}. Readings per cast: ${each}.${gaps ? ` ${gaps} ${gaps === 1 ? "cast has" : "casts have"} no reading and ${gaps === 1 ? "is" : "are"} left as a gap.` : ""} The line breaks where a month has no cast.`,
        `${known.length} キャスト。各点は深度0〜${depth} mの測定値の中央値です（1キャストあたり ${each} 件）。${gaps ? `測定値のない ${gaps} キャストは空白です。` : ""}観測のない月では線が途切れます。`)}</figcaption>
    <Numbers title={title} locale={locale} head={[say(locale, "Date", "日付"), say(locale, "Readings (n)", "測定数（n）"), say(locale, "Median", "中央値"), say(locale, "Lowest", "最小"), say(locale, "Highest", "最大")]}
      rows={points.map((p) => [formatDay(p.date, locale), p.n, ...[p.median, p.min, p.max].map((v) => reading(v, locale, measure.unit))])} />
  </figure>;
}
