"use client";
/** Draws the charts and maps attached to a chat answer, using the same charts as the eDNA pages. */
import { CatalogueMap } from "./catalogue-map";
import { ShareColumns, TemperatureChart } from "./edna-charts";
import { say } from "./edna-model";
import { columnLabel, compareNote, figureTitle, oceanNearby, periodDate, pointLabel, type AnswerFigure, type CompareFigure } from "./answer-figures";
import type { Locale } from "./model";

const share = (c: { samples: number; detected: number }) => ({ samples: c.samples, detected: c.detected, share: c.samples ? c.detected / c.samples : null });

/** `own`: the name-bearing wrapper has said whose data it is; the marks then take the colour of the person's own data. */
function Figure({ figure, locale, own = false }: { figure: AnswerFigure | CompareFigure; locale: Locale; own?: boolean }) {
  if (figure.kind === "own") return <>
    <p className="assistant-figure-own">{figure.figure.kind === "compare" ? say(locale, `Your data: ${figure.dataset}, beside OCEAN's`, `自分のデータ：${figure.dataset}（OCEANのデータと並べて表示）`) : say(locale, `Your data: ${figure.dataset}`, `自分のデータ：${figure.dataset}`)}</p>
    <Figure figure={figure.figure} locale={locale} own />
    {!!figure.not_shown && <p className="assistant-figure-note">{say(locale, `${figure.not_shown} more of your sites ${figure.not_shown === 1 ? "is" : "are"} not on this map.`, `このほか自分の地点 ${figure.not_shown} か所は地図に表示していません。`)}</p>}
  </>;
  const title = figureTitle(figure, locale);
  if (figure.kind === "compare") return <>
    <ShareColumns locale={locale} title={title} columns={[{ key: "yours", label: say(locale, "Your site", "自分の地点"), own: true, ...share(figure.yours) }, { key: "ocean", label: oceanNearby(figure, locale), ...share(figure.ocean) }]} />
    <p className="assistant-figure-note">{compareNote(figure, locale)}</p>
  </>;
  if (figure.kind === "share") return <ShareColumns locale={locale} title={title}
    columns={figure.columns.map((c) => ({ key: c.key, label: columnLabel(figure, c.key, locale), own, ...share(c) }))} />;
  if (figure.kind === "map") return <figure className="ec-figure">
    <CatalogueMap height={280} locale={locale} label={title}
      layers={{ areas: [], places: [], sites: figure.points.map((p, i) => ({ lat: p.lat, lon: p.lon, count: p.samples, own, key: String(i), label: pointLabel(p, locale) })) }} />
    <figcaption>{title}{say(locale, ". Circle size shows the number of samples; point at a circle for its counts.", "。円の大きさはサンプル数です。円にカーソルを合わせると件数が表示されます。")}</figcaption>
    <ul className="sr-only">{figure.points.map((p, i) => <li key={i}>{pointLabel(p, locale)}</li>)}</ul>
  </figure>;
  return <TemperatureChart locale={locale} title={title} line
    sstLabel={say(locale, `Mean of daily satellite SST (MUR) at one point for ${figure.area}`, `${figure.area}の代表地点1点における衛星海面水温（MUR）日別値の平均`)}
    points={figure.points.map((p) => ({ date: periodDate(p.period), water: null, sst: p.mean_c }))} />;
}

export function AnswerFigures({ figures, locale }: { figures: AnswerFigure[]; locale: Locale }) {
  if (!figures.length) return null;
  return <section className="assistant-figures" aria-label={say(locale, "Charts from the data used", "使ったデータの図")}>
    {figures.map((figure, i) => <div key={i} className="assistant-figure"><Figure figure={figure} locale={locale} /></div>)}
    <p className="assistant-figure-note">{say(locale, "Drawn directly from the data the answer looked up, not written by the AI model.", "図は回答が参照したデータから直接描いたもので、AIモデルが書いたものではありません。")}</p>
  </section>;
}
