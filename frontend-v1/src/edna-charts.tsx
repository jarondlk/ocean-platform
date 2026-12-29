"use client";
/** Small charts shared by the eDNA pages and chat answers. Plain HTML and SVG; each chart also gives its numbers as a table: to open under it, or for screen readers alone where the chart shows them all. */
import type { ReactNode } from "react";
import type { Locale } from "./model";
import { axisEnds, number, percent, rankLabel, say } from "./edna-model";
import { useWidth } from "./page-hooks";
import "./edna.css";

export type ShareColumn = { key: string; label: string; samples: number; detected: number; share: number | null; /** From the person's own data: drawn in its colour. */ own?: boolean };

function DataTable({ caption, head, rows }: { caption: string; head: string[]; rows: ReactNode[][] }) {
  return <table className="sr-only"><caption>{caption}</caption><thead><tr>{head.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
    <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => j === 0 ? <th key={j} scope="row">{c}</th> : <td key={j}>{c}</td>)}</tr>)}</tbody></table>;
}

/** A table that can be wider than the page: reachable by keyboard, so that it can be scrolled. */
export function Wide({ label, id, children }: { label: string; id?: string; children: ReactNode }) {
  return <div className="ep-table-wrap" id={id} tabIndex={0} role="region" aria-label={label}>{children}</div>;
}

/** The numbers a chart is drawn from, closed until asked for. */
export function Numbers({ title, head, rows, locale }: { title: string; head: string[]; rows: ReactNode[][]; locale: Locale }) {
  return <details className="ec-numbers"><summary>{say(locale, "Numbers", "数値")}</summary>
    <Wide label={title}><table className="ep-table"><thead><tr>{head.map((h, i) => <th key={i} scope="col" className={i ? "num" : undefined}>{h}</th>)}</tr></thead>
      <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => j ? <td key={j} className="num">{c}</td> : <th key={j} scope="row">{c}</th>)}</tr>)}</tbody></table></Wide></details>;
}

/** Share of samples with a detection, one column per group (year, month, site). Column height is the share; the sample count sits under it. */
export function ShareColumns({ columns, title, locale }: { columns: ShareColumn[]; title: string; locale: Locale }) {
  return <figure className="ec-figure">
    <div className="ec-columns" role="img" tabIndex={0} aria-label={title}>
      {columns.map((c) => <div key={c.key} className={c.own ? "ec-column ec-own" : "ec-column"} title={say(locale, `${c.label}: ${c.detected} of ${c.samples} samples (${percent(c.share, locale)})`, `${c.label}：${c.samples} 試料中 ${c.detected}（${percent(c.share, locale)}）`)}>
        <span className="ec-value">{c.samples ? percent(c.share, locale) : ""}</span>
        <span className="ec-track"><span className="ec-fill" style={{ height: `${Math.max(c.share ? 2 : 0, (c.share ?? 0) * 100)}%` }} /></span>
        <span className="ec-label">{c.label}</span>
        <span className="ec-n">n={c.samples}</span>
      </div>)}
    </div>
    <figcaption>{title}{say(locale, ". n = samples examined.", "。n = 調べた試料数。")}</figcaption>
    <DataTable caption={title} head={[say(locale, "Group", "区分"), say(locale, "Samples", "試料"), say(locale, "With detection", "検出あり"), say(locale, "Share", "割合")]}
      rows={columns.map((c) => [c.label, number(c.samples, locale), number(c.detected, locale), percent(c.share, locale)])} />
  </figure>;
}

/** Taxa by the share of samples they were found in, one row each. The full track is every sample examined, so bars never look larger than their share. */
export function TaxonBars({ rows, samples, title, locale, own = false }: { rows: { taxon: string; rank?: string | null; detected: number }[]; samples: number; title: string; locale: Locale; own?: boolean }) {
  // Names of families and higher groups are set upright, genus and species in italics.
  const name = (r: { taxon: string; rank?: string | null }) => <><span className={r.rank && !["species", "genus"].includes(r.rank) ? undefined : "ep-sci"}>{r.taxon}</span>{r.rank && r.rank !== "species" && <span className="ep-rank">{rankLabel(r.rank, locale)}</span>}</>;
  return <figure className="ec-figure">
    <h3 className="ec-title">{title}</h3>
    <div className={own ? "ec-bars ec-own" : "ec-bars"} aria-hidden="true">
      {rows.map((r) => <div key={r.taxon} className="ec-bar" title={say(locale, `${r.taxon}: ${r.detected} of ${samples} samples (${percent(r.detected / samples, locale)})`, `${r.taxon}：${samples} 試料中 ${r.detected}（${percent(r.detected / samples, locale)}）`)}>
        <span className="ec-bar-name">{name(r)}</span>
        <span className="ec-bar-track"><span style={{ width: `${r.detected / samples * 100}%` }} /></span>
        <span className="ec-bar-value">{percent(r.detected / samples, locale)}</span>
        <span className="ec-bar-n">{number(r.detected, locale)}/{number(samples, locale)}</span>
      </div>)}
    </div>
    <figcaption>{say(locale, `Share of the ${number(samples, locale)} samples examined. A detection doesn't show how many fish there were.`, `調べた${number(samples, locale)}試料に占める割合。検出は魚の数を示すものではありません。`)}</figcaption>
    <DataTable caption={title} head={[say(locale, "Taxon", "分類群"), say(locale, "Samples", "試料"), say(locale, "With detection", "検出あり"), say(locale, "Share", "割合")]}
      rows={rows.map((r) => [name(r), number(samples, locale), number(r.detected, locale), percent(r.detected / samples, locale)])} />
  </figure>;
}

/** Counts per period (for example samples per month), oldest first; empty periods stay as gaps. */
export function CountColumns({ rows, title, unit, locale, firstLabel, lastLabel }: { rows: { key: string; label: string; value: number }[]; title: string; unit: string; locale: Locale; firstLabel: string; lastLabel: string }) {
  const peak = Math.max(1, ...rows.map((r) => r.value));
  return <figure className="ec-figure">
    <div className="ec-counts" aria-hidden="true"><span className="ec-peak">{peak}</span>
      {rows.map((r) => <span key={r.key} className="ec-count" title={`${r.label}: ${r.value} ${unit}`} style={{ height: r.value ? `${Math.max(3, (r.value / peak) * 100)}%` : 0 }} />)}</div>
    <div className="ec-axis" aria-hidden="true"><span>{firstLabel}</span><span>{lastLabel}</span></div>
    <figcaption>{title}</figcaption>
    <Numbers title={title} locale={locale} head={[say(locale, "Period", "期間"), unit]} rows={rows.filter((r) => r.value).map((r) => [r.label, number(r.value, locale)])} />
  </figure>;
}

export type TemperaturePoint = { date: string; /** For a mean of a month or year, which has no day of its own. */ label?: string; water: number | null; sst: number | null };

/** Water temperature recorded with each sample and the satellite sea-surface temperature for the same day, over time. */
export function TemperatureChart({ points, title, locale, sstLabel, line = false }: { points: TemperaturePoint[]; title: string; locale: Locale; sstLabel?: string; line?: boolean }) {
  const [W, ref] = useWidth(280, 860, 360);
  const hasWater = points.some((p) => p.water != null), hasSst = points.some((p) => p.sst != null);
  const values = points.flatMap((p) => [p.water, p.sst]).filter((v): v is number => v != null);
  if (!values.length) return <p className="ch-caption">{say(locale, "No temperature was recorded for these samples.", "これらの試料には水温の記録がありません。")}</p>;
  const times = points.map((p) => Date.parse(p.date));
  const t0 = Math.min(...times), t1 = Math.max(...times), span = Math.max(1, t1 - t0);
  const low = Math.floor(Math.min(...values)), high = Math.ceil(Math.max(...values)), range = Math.max(1, high - low);
  const H = 200, L = 34, R = 8, T = 10, B = 22;
  const x = (t: number) => t0 === t1 ? (L + W - R) / 2 : L + ((t - t0) / span) * (W - L - R), y = (v: number) => T + (1 - (v - low) / range) * (H - T - B);
  const named = [t0, t1].map((t) => points[times.indexOf(t)].label), ends = named[0] && named[1] ? [...new Set(named)] : axisEnds(t0, t1, locale);
  return <figure className="ec-figure ec-time" ref={ref}>
    <svg className="ec-svg" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${title}: ${low}–${high} °C`}>
      <line x1={L} x2={W - R} y1={y(low)} y2={y(low)} className="ec-gridline" /><line x1={L} x2={W - R} y1={y(high)} y2={y(high)} className="ec-gridline" />
      <text x={L - 6} y={y(high) + 4} textAnchor="end" className="ec-tick">{high}°</text><text x={L - 6} y={y(low) + 4} textAnchor="end" className="ec-tick">{low}°</text>
      {ends.map((end, i) => <text key={i} x={i ? W - R : ends.length > 1 ? L : (L + W - R) / 2} y={H - 6} textAnchor={i ? "end" : ends.length > 1 ? "start" : "middle"} className="ec-tick">{end}</text>)}
      {line && <polyline className="ec-line-sst" points={points.flatMap((p, i) => p.sst == null ? [] : [`${x(times[i])},${y(p.sst)}`]).join(" ")} />}
      {points.map((p, i) => p.sst == null ? null : <circle key={`s${i}`} cx={x(times[i])} cy={y(p.sst)} r={3} className="ec-dot-sst" />)}
      {points.map((p, i) => p.water == null ? null : <circle key={`w${i}`} cx={x(times[i])} cy={y(p.water)} r={3} className="ec-dot-water" />)}
    </svg>
    <figcaption>{hasWater && <><span className="ec-key ec-key-water" aria-hidden="true" />{say(locale, "Water temperature recorded with the sample", "試料とともに記録された水温")}</>}
      {hasSst && <><span className="ec-key ec-key-sst" aria-hidden="true" />{sstLabel ?? say(locale, "Satellite sea-surface temperature (MUR) for that day", "その日の衛星海面水温（MUR）")}</>}</figcaption>
    <Numbers title={title} locale={locale} head={[say(locale, "Date", "日付"), ...(hasWater ? [say(locale, "Water (°C)", "水温（°C）")] : []), ...(hasSst ? [say(locale, "Satellite SST (°C)", "衛星海面水温（°C）")] : [])]}
      rows={points.map((p) => [p.label ?? p.date, ...(hasWater ? [p.water ?? "—"] : []), ...(hasSst ? [p.sst ?? "—"] : [])])} />
  </figure>;
}


export type PairColumn = { key: string; label: string; a: number | null; b: number | null; n?: number };

/** Two things side by side in each group (year or month), on one scale. `max` fixes the top of the scale; otherwise it is the largest value. */
export function PairColumns({ columns, names, title, format, locale, max, sci = false }: { columns: PairColumn[]; names: [string, string]; title: string; format: (value: number | null) => string; locale: Locale; max?: number; sci?: boolean }) {
  const top = max ?? Math.max(1, ...columns.flatMap((c) => [c.a ?? 0, c.b ?? 0]));
  const height = (v: number | null) => v ? `${Math.max(2, (v / top) * 100)}%` : 0;
  const counted = columns.some((c) => c.n != null);
  return <figure className="ec-figure">
    <div className="ec-legend" aria-hidden="true">{names.map((n, i) => <span key={n}><span className={`cmp-key cmp-key-${i ? "b" : "a"}`} /><span className={sci ? "ep-sci" : undefined}>{n}</span></span>)}</div>
    <div className="ec-pair-axis" aria-hidden="true"><span>{say(locale, `Top of scale: ${format(top)}`, `目盛りの上端：${format(top)}`)}</span></div>
    <div className="ec-pairs" role="img" tabIndex={0} aria-label={title}>{columns.map((c) => <div key={c.key} className="ec-pair" title={`${c.label}\n${names[0]}: ${format(c.a)}\n${names[1]}: ${format(c.b)}${c.n != null ? `\nn=${c.n}` : ""}`}>
      <span className="ec-pair-bars"><span className="cmp-fill-a" style={{ height: height(c.a) }} /><span className="cmp-fill-b" style={{ height: height(c.b) }} /></span>
      <span className="ec-label">{c.label}</span>{c.n != null && <span className="ec-n">n={c.n}</span>}</div>)}</div>
    <figcaption>{title}{counted ? say(locale, ". n = samples examined.", "。n = 調べた試料数。") : say(locale, ".", "。")}</figcaption>
    <Numbers title={title} locale={locale} head={[say(locale, "Group", "区分"), ...(counted ? [say(locale, "Samples", "試料")] : []), ...names]}
      rows={columns.map((c) => [c.label, ...(counted ? [number(c.n ?? 0, locale)] : []), format(c.a), format(c.b)])} />
  </figure>;
}
