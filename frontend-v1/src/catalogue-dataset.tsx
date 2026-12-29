"use client";
/** A plain page for one dataset: what it is, when and where, and where it came from. */
import { useMemo, type ReactNode } from "react";
import { ArrowLeft, ArrowRight, RotateCcw, Wrench } from "lucide-react";
import type { CatalogueClient } from "./catalogue-service";
import { collectionLabel, reviewLabel, reviewState } from "./review";
import { datasetName, familyName, formatPeriod, formatPoint, recordSummary, technicalUrl, type CatalogueSummary, type SummaryDataset } from "./catalogue-summary";
import { CatalogueMap } from "./catalogue-map";
import { mapLayers, useCatalogueSummary } from "./catalogue-home";
import { Numbers } from "./edna-charts";
import { ProvenanceCard } from "./provenance-card";
import { CtdEntry } from "./ctd-pages";
import type { Locale } from "./model";

const say = (locale: Locale, en: string, ja: string) => locale === "en" ? en : ja;
const FAMILY_CLASS = { edna_metabarcoding: "edna", remote_sensing: "sst", ctd: "ctd", metagenome: "metagenome" } as const;

export function CatalogueDataset({ client, locale, id, snapshotId, go }: { client: CatalogueClient; locale: Locale; id: string; snapshotId: string | null; go: (url: string) => void }) {
  const state = useCatalogueSummary(client);
  const back = <a className="text-button cd-back" href="/?view=catalogue" onClick={(event) => { event.preventDefault(); go("/?view=catalogue"); }}><ArrowLeft size={15} />{say(locale, "All datasets", "すべてのデータセット")}</a>;
  if (state.status !== "ready") return <section className="catalogue-home cd-page">{back}<div className="ch-notice" role={state.status === "error" ? "alert" : "status"}>
    {state.status === "error" ? <><div><strong>{say(locale, "This dataset page couldn't be loaded", "このデータセットのページを読み込めませんでした")}</strong><p>{say(locale, "Try again in a moment.", "少し待ってから再試行してください。")}</p></div>
      <div className="ch-notice-actions"><button className="button primary" onClick={state.retry}><RotateCcw size={15} aria-hidden="true" />{say(locale, "Try again", "再試行")}</button>
        {snapshotId && <button className="button secondary" onClick={() => go(technicalUrl({ id, snapshot_id: snapshotId }))}>{say(locale, "Open in the catalogue tree", "カタログのツリーで開く")}<ArrowRight size={15} /></button>}</div></>
      : <><span className="ch-spinner" aria-hidden="true" /><strong>{state.status === "building" ? say(locale, "Reading every collection…", "すべてのコレクションを読み込み中…") : say(locale, "Loading…", "読み込み中…")}</strong></>}</div></section>;
  const dataset = state.summary.datasets.find((d) => d.id === id && (!snapshotId || d.snapshot_id === snapshotId));
  if (!dataset) return <section className="catalogue-home cd-page">{back}<div className="ch-notice" role="alert"><strong>{say(locale, "This dataset is not in the current catalogue", "このデータセットは現在のカタログにありません")}</strong><p>{say(locale, "It may belong to an older data version or be outside your access.", "古いデータの版か、アクセス範囲外の可能性があります。")}</p></div></section>;
  return <DatasetPage summary={state.summary} dataset={dataset} client={client} locale={locale} go={go} back={back} />;
}

function DatasetPage({ summary, dataset, client, locale, go, back }: { summary: CatalogueSummary; dataset: SummaryDataset; client: CatalogueClient; locale: Locale; go: (url: string) => void; back: ReactNode }) {
  const layers = useMemo(() => mapLayers(summary, [dataset], locale), [summary, dataset, locale]);
  const hasMap = layers.sites.length + layers.areas.length + layers.places.length > 0;
  const cls = FAMILY_CLASS[dataset.family];
  const review = reviewState(dataset.snapshot_id, dataset.review);
  const open = (section?: string) => go(technicalUrl(dataset, section));
  const where = dataset.family === "edna_metabarcoding" ? dataset.sites ? say(locale, `${layers.sites.length} sample sites`, `${layers.sites.length} 地点`)
      : say(locale, `${layers.sites.length} sites across project ${dataset.project ?? ""}`, `プロジェクト ${dataset.project ?? ""} 全体で ${layers.sites.length} 地点`)
    : dataset.family === "remote_sensing" ? say(locale, "38–39°N, 141–142°E (off Miyagi)", "北緯38–39度・東経141–142度（宮城沖）")
    : dataset.family === "ctd" ? say(locale, "Onagawa Bay (named in the file; no coordinates)", "女川湾（ファイル名による。座標なし）")
    : say(locale, "Not recorded in the catalogue", "カタログに記録なし");
  return <section className="catalogue-home cd-page" aria-label={dataset.title[locale]}>
    {back}
    <header className="cd-heading">
      <span className={`ch-tag ch-${cls}`}><span className={`ch-dot ch-${cls}`} aria-hidden="true" />{familyName(dataset.family, locale)}{dataset.project ? ` · ${dataset.project}` : ""}</span>
      <h1>{datasetName(dataset, locale)}</h1>
      {dataset.runs?.length ? <p className="cd-subtitle">{dataset.title[locale]}{dataset.runs.length > 3 ? ` · ${say(locale, "runs", "実行")}: ${dataset.runs.join(", ")}` : ""}</p> : null}
    </header>
    {review !== "approved" && <p className="cd-warning">{reviewLabel(review, locale)}{say(locale, ". ", "。")}{dataset.family === "edna_metabarcoding"
      ? say(locale, "This is an inventory of which samples exist. Read counts are sequencing signals, not fish numbers, and controls are included in the raw tables.", "どの試料があるかを示す目録です。リード数はシーケンスの信号で魚の数ではありません。生のテーブルには対照も含まれます。")
      : say(locale, "Treat this as beta data: check the limits under “Where it came from” before relying on it.", "ベータデータとして扱い、利用前に「出典」の制約を確認してください。")}</p>}
    <dl className="cd-facts">
      <div><dt>{say(locale, "When", "時期")}</dt><dd>{formatPeriod(dataset.period, locale)}</dd></div>
      <div><dt>{say(locale, "What", "内容")}</dt><dd>{recordSummary(dataset, locale)}</dd></div>
      <div><dt>{say(locale, "Where", "場所")}</dt><dd>{where}</dd></div>
      <div><dt>{say(locale, "Status", "状態")}</dt><dd>{reviewLabel(review, locale)}</dd></div>
    </dl>
    {dataset.family === "ctd" && <CtdEntry locale={locale} go={go} />}
    <div className="ch-visuals">
      <section className="ch-panel"><h2>{say(locale, "Records per month", "月ごとの記録数")}</h2>{dataset.months.length ? <MonthBars dataset={dataset} locale={locale} />
        : <p className="ch-caption">{dataset.family === "remote_sensing" ? say(locale, `One value per day, ${formatPeriod(dataset.period, locale)}${dataset.missing_days ? `; ${dataset.missing_days} days have no value` : ""}.`, `${formatPeriod(dataset.period, locale)}の毎日1つの値${dataset.missing_days ? `（${dataset.missing_days} 日は値なし）` : ""}。`) : say(locale, "No collection dates are recorded.", "収集日の記録はありません。")}</p>}</section>
      <section className="ch-panel"><h2>{say(locale, "Where", "場所")}</h2>{hasMap ? <CatalogueMap layers={layers} locale={locale} height={300} label={say(locale, `Map of ${dataset.title.en}`, `${dataset.title.ja}の地図`)} /> : <p className="ch-caption">{say(locale, "This dataset has no coordinates in the catalogue.", "このデータセットにはカタログ上の座標がありません。")}</p>}</section>
    </div>
    <section className="ch-panel cd-tables"><h2>{say(locale, "Look at the data", "データを見る")}</h2>
      <ul>{Object.entries(dataset.tables).map(([name, rows]) => <li key={name}><code>{name}</code><span>{rows == null ? say(locale, "row count unknown", "行数不明") : say(locale, `${rows.toLocaleString("en-US")} rows`, `${rows.toLocaleString("ja-JP")} 行`)}</span></li>)}</ul>
      <div className="cd-actions"><button className="button secondary" onClick={() => open("tables")}>{say(locale, "Open the tables", "テーブルを開く")}<ArrowRight size={15} /></button><button className="button secondary" onClick={() => open("coverage")}>{say(locale, "Coverage details", "カバレッジの詳細")}</button></div></section>
    <section className="ch-panel"><h2>{say(locale, "Where it came from", "出典")}</h2><ProvenanceCard client={client} node={{ source_family: dataset.family }} projectId={dataset.project ?? undefined} locale={locale} /></section>
    <details className="cd-technical"><summary><Wrench size={14} aria-hidden="true" />{say(locale, "Technical details", "技術的な詳細")}</summary>
      <dl className="cd-facts"><div><dt>{say(locale, "Catalogue ID", "カタログID")}</dt><dd><code>{dataset.id}</code></dd></div><div><dt>{say(locale, "Collection", "コレクション")}</dt><dd>{(dataset.collection && collectionLabel(dataset.snapshot_id, dataset.collection, locale)) ?? "—"}</dd></div><div><dt>{say(locale, "Data version", "データの版")}</dt><dd><code>{dataset.snapshot_id}</code></dd></div><div><dt>{say(locale, "Availability", "利用状況")}</dt><dd>{dataset.availability ?? "—"}</dd></div></dl>
      <button className="text-button" onClick={() => open()}>{say(locale, "Open in the catalogue tree (methods, provenance references, related records)", "カタログのツリーで開く（手法・来歴の参照・関連記録）")}<ArrowRight size={14} /></button></details>
  </section>;
}

/** Bars for each month from the first to the last record; empty months stay visible as gaps. */
export function MonthBars({ dataset, locale }: { dataset: SummaryDataset; locale: Locale }) {
  const counts = new Map(dataset.months);
  const first = dataset.months[0][0], last = dataset.months.at(-1)![0];
  const months: string[] = [];
  for (let [y, m] = first.split("-").map(Number); `${y}-${String(m).padStart(2, "0")}` <= last; m === 12 ? (y++, m = 1) : m++) months.push(`${y}-${String(m).padStart(2, "0")}`);
  const peak = Math.max(...counts.values());
  const unit = dataset.family === "ctd" ? say(locale, "casts", "キャスト") : dataset.family === "metagenome" ? say(locale, "libraries", "ライブラリ") : say(locale, "samples", "試料");
  return <figure className="cd-bars">
    <div className="cd-bars-plot" role="img" aria-label={say(locale, `${unit} per month, ${formatPoint(first, locale)} to ${formatPoint(last, locale)}; most in one month: ${peak}`, `${formatPoint(first, locale)}から${formatPoint(last, locale)}までの月ごとの${unit}数。最大 ${peak}`)}>
      <span className="cd-peak">{peak}</span>
      {months.map((month) => { const c = counts.get(month) ?? 0; return <span key={month} className={`cd-bar ch-${FAMILY_CLASS[dataset.family]}`} title={`${formatPoint(month, locale)}: ${c} ${unit}`} style={{ height: c ? `${Math.max(3, (c / peak) * 100)}%` : 0 }} />; })}
    </div>
    <figcaption><span>{formatPoint(first, locale)}</span><span>{say(locale, `${unit} per month`, `月ごとの${unit}数`)}</span><span>{formatPoint(last, locale)}</span></figcaption>
    <Numbers title={say(locale, `${unit} per month`, `月ごとの${unit}数`)} locale={locale} head={[say(locale, "Month", "月"), unit]} rows={dataset.months.map(([month, count]) => [formatPoint(month, locale), String(count)])} />
  </figure>;
}
