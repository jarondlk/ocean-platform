"use client";
/** Draws the charts and maps attached to a chat answer, using the same charts as the eDNA pages. */
import { useState, type PointerEvent } from "react";
import { CatalogueMap } from "./catalogue-map";
import { axisTicks, runs } from "./ctd-model";
import { Numbers, ShareColumns, TaxonBars, TemperatureChart } from "./edna-charts";
import { decimals, formatMonth, say } from "./edna-model";
import { columnLabel, compareNote, ctdGroup, ctdNote, ctdNumber, ctdValue, figureTitle, joinedNote, oceanNearby, periodDate, placeNote, pointLabel, type AnswerFigure, type CompareFigure, type CtdFigure } from "./answer-figures";
import type { Locale } from "./model";

const share = (c: { samples: number; detected: number }) => ({ samples: c.samples, detected: c.detected, share: c.samples ? c.detected / c.samples : null });

const W = 360;
const monthIndex = (key: string) => Number(key.slice(0, 4)) * 12 + Number(key.slice(5)) - 1;

/** Mean, lowest and highest of one measurement: against depth with the surface at the top, or month by month. The line breaks where nothing was measured. */
function CtdRange({ figure, locale }: { figure: CtdFigure; locale: Locale }) {
  const [at, setAt] = useState<number | null>(null);
  const { groups } = figure, deep = figure.by === "depth", title = figureTitle(figure, locale);
  const fine = decimals(figure.unit) > 3, value = (n: number) => ctdNumber(n, figure.unit);
  const H = deep ? 300 : 210, L = deep ? 40 : fine ? 60 : 48, R = fine ? 26 : 16, T = deep ? 26 : 12, B = deep ? 10 : 26;
  // Where each group sits: its band's middle and edges in metres, or its month.
  const spots = groups.map((g) => { const [from, to] = deep ? g.key.split("-").map(Number) : [monthIndex(g.key), monthIndex(g.key) + 1]; return { from, to, mid: (from + to) / 2 }; });
  const values = axisTicks(Math.min(...groups.map((g) => g.min)), Math.max(...groups.map((g) => g.max)), deep ? fine ? 2 : 3 : 4);
  const low = values[0], high = values[values.length - 1], start = deep ? 0 : spots[0].from, end = spots[spots.length - 1].to;
  const down = deep ? axisTicks(0, end, 5) : [], last = deep ? down[down.length - 1] : end;
  const v = (n: number) => deep ? L + (n - low) / (high - low) * (W - L - R) : T + (1 - (n - low) / (high - low)) * (H - T - B);
  const p = (n: number) => deep ? T + n / last * (H - T - B) : L + (n - start) / (last - start) * (W - L - R);
  const xy = (value: number, place: number): [number, number] => deep ? [v(value), p(place)] : [p(place), v(value)];
  const every = Math.ceil((end - start) / 4), months = deep ? [] : Array.from({ length: Math.ceil((end - start) / every) }, (_, i) => start + i * every);
  const thick = Math.max(2, Math.min(8, ...spots.map((s) => Math.abs(p(s.to) - p(s.from)) * 0.6)));
  const point = (event: PointerEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect(), place = deep ? (event.clientY - box.top) / box.height * H : (event.clientX - box.left) / box.width * W;
    let nearest = 0; spots.forEach((s, i) => { if (Math.abs(p(s.mid) - place) < Math.abs(p(spots[nearest].mid) - place)) nearest = i; });
    setAt(nearest);
  };
  const shown = at === null ? null : groups[at];
  return <figure className="ec-figure assistant-ctd">
    <h3>{title}</h3>
    <p className="assistant-ctd-now" aria-hidden="true">{shown ? say(locale, `${ctdGroup(figure, shown.key, locale)}: mean ${ctdValue(shown.mean, figure.unit)}, ${value(shown.min)} to ${value(shown.max)} (n = ${shown.n})`, `${ctdGroup(figure, shown.key, locale)}：平均 ${ctdValue(shown.mean, figure.unit)}、${value(shown.min)}～${value(shown.max)}（n = ${shown.n}）`) : "\u00a0"}</p>
    <svg className="ec-svg" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title} onPointerMove={point} onPointerDown={point} onPointerLeave={() => setAt(null)}>
      {values.map((n) => <g key={n}>{deep ? <><line x1={v(n)} x2={v(n)} y1={T} y2={H - B} className="ec-gridline" /><text x={v(n)} y={T - 9} textAnchor="middle" className="ec-tick">{value(n)}</text></>
        : <><line x1={L} x2={W - R} y1={v(n)} y2={v(n)} className="ec-gridline" /><text x={L - 6} y={v(n) + 4} textAnchor="end" className="ec-tick">{value(n)}</text></>}</g>)}
      {down.map((d) => <g key={d}><line x1={L} x2={W - R} y1={p(d)} y2={p(d)} className="ec-gridline" /><text x={L - 6} y={p(d) + 4} textAnchor="end" className="ec-tick">{d}</text></g>)}
      {deep && <text x={2} y={T - 9} className="ec-tick">m</text>}
      {months.map((m) => <text key={m} x={p(m + 0.5)} y={H - 8} textAnchor="middle" className="ec-tick">{ctdGroup(figure, `${Math.floor(m / 12)}-${String(m % 12 + 1).padStart(2, "0")}`, locale)}</text>)}
      {groups.map((g, i) => { const [x1, y1] = xy(g.min, spots[i].mid), [x2, y2] = xy(g.max, spots[i].mid); return <line key={g.key} x1={x1} y1={y1} x2={x2} y2={y2} strokeWidth={thick} className="assistant-ctd-range" />; })}
      {runs(groups.map((g, i) => ({ ...spots[i], mean: g.mean })), () => true, (g, before) => g.from !== before.to).map((run, i) => <polyline key={i} className="assistant-ctd-line" points={run.map((g) => xy(g.mean, g.mid).map((n) => n.toFixed(1)).join(",")).join(" ")} />)}
      {groups.map((g, i) => { const [x, y] = xy(g.mean, spots[i].mid); return <circle key={g.key} cx={x} cy={y} r={i === at ? 5 : groups.length > 40 ? 2.5 : 3.5} className="assistant-ctd-dot" />; })}
    </svg>
    <figcaption>{ctdNote(figure, locale)}</figcaption>
    <Numbers title={title} locale={locale} head={[deep ? say(locale, "Depth", "水深") : say(locale, "Month", "月"), say(locale, "Readings", "測定値の数"), say(locale, "Mean", "平均"), say(locale, "Lowest", "最小"), say(locale, "Highest", "最大")]}
      rows={groups.map((g) => [ctdGroup(figure, g.key, locale), g.n, value(g.mean), value(g.min), value(g.max)])} />
  </figure>;
}

/** `own`: the name-bearing wrapper has said whose data it is; the marks then take the colour of the person's own data. */
function Figure({ figure, locale, own = false }: { figure: AnswerFigure | CompareFigure | CtdFigure; locale: Locale; own?: boolean }) {
  if (figure.kind === "own") return <>
    <p className="assistant-figure-own">{figure.figure.kind === "compare" ? say(locale, `Your data: ${figure.dataset}, beside OCEAN's`, `自分のデータ：${figure.dataset}（OCEANのデータと並べて表示）`) : say(locale, `Your data: ${figure.dataset}`, `自分のデータ：${figure.dataset}`)}</p>
    <Figure figure={figure.figure} locale={locale} own />
    {!!figure.not_shown && <p className="assistant-figure-note">{say(locale, `${figure.not_shown} more of your sites ${figure.not_shown === 1 ? "is" : "are"} not on this map.`, `このほか自分の地点 ${figure.not_shown} か所は地図に表示していません。`)}</p>}
  </>;
  if (figure.kind === "ctd") return <CtdRange figure={figure} locale={locale} />;
  const title = figureTitle(figure, locale);
  if (figure.kind === "compare") return <>
    <ShareColumns locale={locale} title={title} columns={[{ key: "yours", label: say(locale, "Your site", "自分の地点"), own: true, ...share(figure.yours) }, { key: "ocean", label: oceanNearby(figure, locale), ...share(figure.ocean) }]} />
    <p className="assistant-figure-note">{compareNote(figure, locale)}</p>
  </>;
  if (figure.kind === "share") return <ShareColumns locale={locale} title={title}
    columns={figure.columns.map((c) => ({ key: c.key, label: columnLabel(figure, c.key, locale), own, ...share(c) }))} />;
  if (figure.kind === "top") return <>
    <TaxonBars locale={locale} title={title} samples={figure.samples} rows={figure.taxa} own={own} />
    {placeNote(figure, locale) && <p className="assistant-figure-note">{placeNote(figure, locale)}</p>}
  </>;
  if (figure.kind === "map") return <figure className="ec-figure">
    <CatalogueMap height={280} locale={locale} label={title}
      layers={{ areas: [], places: [], sites: figure.points.map((p, i) => ({ lat: p.lat, lon: p.lon, count: p.samples, own, key: String(i), label: pointLabel(p, locale) })) }} />
    <figcaption>{title}{say(locale, ". Circle size shows the number of samples; point at a circle for its counts.", "。円の大きさは試料数です。円にカーソルを合わせると件数が表示されます。")}{joinedNote(figure, locale, own) && ` ${joinedNote(figure, locale, own)}`}</figcaption>
    <ul className="sr-only">{figure.points.map((p, i) => <li key={i}>{pointLabel(p, locale)}</li>)}</ul>
  </figure>;
  return <TemperatureChart locale={locale} title={title} line
    sstLabel={say(locale, `Mean of daily satellite SST (MUR) at one point for ${figure.area}`, `${figure.area}の代表地点1点における衛星海面水温（MUR）日別値の平均`)}
    points={figure.points.map((p) => ({ date: periodDate(p.period), label: p.period.length === 4 ? p.period : formatMonth(p.period, locale), water: null, sst: p.mean_c }))} />;
}

export function AnswerFigures({ figures, later = 0, locale }: { figures: AnswerFigure[]; later?: number; locale: Locale }) {
  const missing = later > 0 && <p className="assistant-figure-note">{say(locale, `This answer has ${later === 1 ? "a chart" : `${later} charts`} that this version of OCEAN can't show. ${later === 1 ? "It stays" : "They stay"} in the chat.`,
    `この回答には、このバージョンのOCEANでは表示できない図が${later}点あります。図はチャットに残ります。`)}</p>;
  if (!figures.length) return missing || null;
  return <section className="assistant-figures" aria-label={say(locale, "Charts from the data used", "使ったデータの図")}>
    {figures.map((figure, i) => <div key={i} className="assistant-figure"><Figure figure={figure} locale={locale} /></div>)}
    <p className="assistant-figure-note">{say(locale, "Drawn directly from the data the answer looked up, not written by the AI model.", "図は回答が参照したデータから直接描いたもので、AIモデルが書いたものではありません。")}</p>
    {missing}
  </section>;
}
