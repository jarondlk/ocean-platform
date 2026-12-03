"use client";
/** Draws the charts and maps attached to a chat answer, using the same charts as the eDNA pages. */
import { CatalogueMap } from "./catalogue-map";
import { ShareColumns, TemperatureChart } from "./edna-charts";
import { say } from "./edna-model";
import { columnLabel, figureTitle, periodDate, pointLabel, type AnswerFigure } from "./answer-figures";
import type { Locale } from "./model";

function Figure({ figure, locale }: { figure: AnswerFigure; locale: Locale }) {
  const title = figureTitle(figure, locale);
  if (figure.kind === "share") return <ShareColumns locale={locale} title={title}
    columns={figure.columns.map((c) => ({ key: c.key, label: columnLabel(figure, c.key, locale), samples: c.samples, detected: c.detected, share: c.samples ? c.detected / c.samples : null }))} />;
  if (figure.kind === "map") return <figure className="ec-figure">
    <CatalogueMap height={280} locale={locale} label={title}
      layers={{ areas: [], places: [], sites: figure.points.map((p, i) => ({ lat: p.lat, lon: p.lon, count: p.samples, key: String(i), label: pointLabel(p, locale) })) }} />
    <figcaption>{title}. {say(locale, "Circle size shows the number of samples; point at a circle for its counts.", "円の大きさはサンプル数です。円にカーソルを合わせると件数が表示されます。")}</figcaption>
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
