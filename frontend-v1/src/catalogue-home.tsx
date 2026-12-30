"use client";
/** The Context Catalog front page: every collection in one list, with when and where it was collected. */
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { ArrowRight, ChevronRight, Database, FolderTree, Info, RotateCcw, Search, X } from "lucide-react";
import type { CatalogueClient } from "./catalogue-service";
import { reviewLabel, reviewState } from "./review";
import { FAMILIES, distinctNames, datasetUrl, familyName, formatPeriod, formatPoint, groupSummary, matchesSearch, recordSummary, yearValue,
  type CatalogueSummary, type Family, type FamilyGroup, type Period, type SummaryDataset, type SummaryState } from "./catalogue-summary";
import { Numbers } from "./edna-charts";
import { stationsUrl } from "./ctd-model";
import { CatalogueEntry, useLoad } from "./edna-pages";
import { CatalogueMap, type MapLayers } from "./catalogue-map";
import { sourceRecordUrl, type SourceRegister } from "./source-register";
import { MyDatasets } from "./my-data-page";
import type { MyDataClient } from "./my-data";
import type { Locale } from "./model";
import "./catalogue-home.css";

const say = (locale: Locale, en: string, ja: string) => locale === "en" ? en : ja;
const FAMILY_CLASS: Record<Family, string> = { edna_metabarcoding: "edna", remote_sensing: "sst", ctd: "ctd", metagenome: "metagenome" };
/** The CTD file names Onagawa Bay but holds no coordinates; this point is the bay itself, shown as approximate. */
export const ONAGAWA_BAY = { lat: 38.44, lon: 141.47 };

type Load = { status: "loading" } | { status: "building" } | { status: "ready"; summary: CatalogueSummary } | { status: "error"; code: string };
const remembered = new WeakMap<CatalogueClient, CatalogueSummary>();

/** Loads the summary, asking again while the server is still reading the catalogue. */
export function useCatalogueSummary(client: CatalogueClient): Load & { retry: () => void } {
  const [state, setState] = useState<Load>(() => { const known = remembered.get(client); return known ? { status: "ready", summary: known } : { status: "loading" }; });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (attempt) setState({ status: "loading" });
    if (remembered.has(client) || !client.summary) { if (!client.summary) setState({ status: "error", code: "unsupported" }); return; }
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const ask = () => client.summary!(controller.signal).then((result: SummaryState) => {
      if (result.status === "ready") { remembered.set(client, result.summary); setState({ status: "ready", summary: result.summary }); }
      else { setState({ status: "building" }); timer = setTimeout(ask, result.retryAfter * 1000); }
    }).catch((error: unknown) => {
      if (controller.signal.aborted) return;
      setState({ status: "error", code: error !== null && typeof error === "object" && "code" in error && typeof error.code === "string" ? error.code : "catalogue_unavailable" });
    });
    void ask();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [client, attempt]);
  return { ...state, retry: () => setAttempt((n) => n + 1) };
}

export function useRegister(client: CatalogueClient): SourceRegister | null {
  const [register, setRegister] = useState<SourceRegister | null>(null);
  useEffect(() => {
    if (!client.sources) return;
    const controller = new AbortController();
    client.sources(controller.signal).then(setRegister).catch(() => { /* The footnote is optional. */ });
    return () => controller.abort();
  }, [client]);
  return register;
}

/** Map layers for a set of datasets: eDNA sites, the SST area and the (approximate) CTD bay. */
export function mapLayers(summary: CatalogueSummary, datasets: SummaryDataset[], locale: Locale): MapLayers {
  const n = (v: number) => v.toLocaleString(locale === "en" ? "en-US" : "ja-JP");
  const label = (project: string | null, count: number) => `${project ?? say(locale, "Unknown project", "不明なプロジェクト")} · ${say(locale, `${n(count)} samples`, `${n(count)} 試料`)}`;
  const edna = datasets.filter((d) => d.family === "edna_metabarcoding");
  // One dataset with its own sites shows just those; otherwise sites are per project.
  const own = edna.length === 1 && edna[0].sites ? edna[0] : null;
  const projects = new Set(edna.map((d) => d.project));
  return {
    sites: own ? own.sites!.map(([lat, lon, count]) => ({ lat, lon, count, label: label(own.project, count) }))
      : summary.sites.filter((s) => projects.has(s[2])).map(([lat, lon, project, count]) => ({ lat, lon, count, key: project ?? undefined, label: label(project, count) })),
    areas: datasets.filter((d) => d.area).map((d) => ({ ...d.area!, family: d.family,
      label: say(locale, "Sea-temperature area (38–39°N, 141–142°E)", "海面水温の区画（北緯38–39度・東経141–142度）") })),
    places: datasets.some((d) => d.family === "ctd") ? [{ ...ONAGAWA_BAY, family: "ctd" as Family,
      label: say(locale, "Onagawa Bay — approximate: the CTD file names the bay but has no coordinates", "女川湾（おおよその位置）：CTDファイルに湾名はあるが座標はない") }] : [],
  };
}

export function CatalogueHome({ client, mine, locale, go }: { client: CatalogueClient; mine?: MyDataClient; locale: Locale; go: (url: string) => void }) {
  const state = useCatalogueSummary(client);
  const register = useRegister(client);
  const casts = useLoad(client.ctdStations && ((s) => client.ctdStations!(s)), "ctd-stations");
  const [family, setFamily] = useState<Family | "all">("all");
  const [query, setQuery] = useState("");
  const [project, setProject] = useState<string | null>(null);
  return <section className="catalogue-home" aria-label={say(locale, "Context Catalog", "コンテキストカタログ")}>
    <header className="ch-heading">
      <div><h1>{say(locale, "Context Catalog", "コンテキストカタログ")}</h1></div>
      <a className="text-button ch-advanced" href="/?view=catalogue&tree=1" onClick={(event) => { event.preventDefault(); go("/?view=catalogue&tree=1"); }}><FolderTree size={15} />{say(locale, "Advanced: browse the raw catalogue tree", "詳細：カタログのツリーを閲覧")}</a>
    </header>
    {state.status === "ready" ? <Overview summary={state.summary} lastCast={casts.status === "ready" ? casts.value.coverage.last : null} mine={mine} register={register} locale={locale} go={go} family={family} setFamily={setFamily} query={query} setQuery={setQuery} project={project} setProject={setProject} />
      : state.status === "error" ? <div className="ch-notice ch-notice-error" role="alert"><div><strong>{say(locale, "The catalogue overview couldn't be loaded", "カタログの概要を読み込めませんでした")}</strong>
        <p>{say(locale, "Try again in a moment. Meanwhile you can browse the catalogue tree.", "少し待ってから再試行してください。その間もカタログのツリーは閲覧できます。")}</p>
        <p className="ch-error-code">{say(locale, "Error code", "エラーコード")}: <code>{state.code}</code></p></div>
        <div className="ch-notice-actions"><button className="button primary" onClick={state.retry}><RotateCcw size={15} aria-hidden="true" />{say(locale, "Try again", "再試行")}</button>
          <button className="button secondary" onClick={() => go("/?view=catalogue&tree=1")}>{say(locale, "Browse the catalogue tree", "カタログのツリーを閲覧")}<ArrowRight size={15} /></button></div></div>
      : <div className="ch-notice" role="status" aria-live="polite"><span className="ch-spinner" aria-hidden="true" /><div><strong>{state.status === "building" ? say(locale, "Reading every collection…", "すべてのコレクションを読み込み中…") : say(locale, "Loading the catalogue…", "カタログを読み込み中…")}</strong>
        {state.status === "building" && <p>{say(locale, "The first visit after an update reads each dataset once. This can take a few minutes; the page will fill in by itself.", "更新後の最初の表示では各データセットを一度読み込みます。数分かかることがあります。完了すると自動で表示されます。")}</p>}</div></div>}
  </section>;
}

function Overview({ summary, lastCast, mine, register, locale, go, family, setFamily, query, setQuery, project, setProject }: {
  summary: CatalogueSummary; lastCast: string | null; mine?: MyDataClient; register: SourceRegister | null; locale: Locale; go: (url: string) => void;
  family: Family | "all"; setFamily: (f: Family | "all") => void; query: string; setQuery: (q: string) => void; project: string | null; setProject: (p: string | null) => void;
}) {
  const all = summary.datasets;
  const span = useMemo(() => {
    const years = all.flatMap((d) => d.period ? [Number(d.period.start.slice(0, 4)), Number(d.period.end.slice(0, 4))] : []);
    return years.length ? [Math.min(...years), Math.max(...years)] as const : null;
  }, [all]);
  const reviewed = all.filter((d) => reviewState(d.snapshot_id, d.review) !== "none").length;
  const families = FAMILIES.filter((f) => all.some((d) => d.family === f));
  const shown = all.filter((d) => (family === "all" || d.family === family) && (!project || d.project === project) && matchesSearch(d, query));
  const groups = groupSummary(summary, shown);
  const layers = useMemo(() => mapLayers(summary, all, locale), [summary, all, locale]);
  const chatOnly = register?.entries.filter((e) => e.match === null) ?? [];
  const filtered = family !== "all" || !!project || !!query.trim();
  return <>
    <dl className="ch-stats">
      <Stat label={say(locale, "Sources", "データの種類")} value={String(families.length)} />
      <Stat label={say(locale, "Datasets", "データセット")} value={String(all.length)} />
      <Stat label={say(locale, "Years covered", "対象期間")} value={span ? `${span[0]}–${span[1]}` : "—"} />
      <Stat label={say(locale, "Internally reviewed", "内部レビュー済み")} value={say(locale, `${reviewed} of ${all.length}`, `${all.length} 件中 ${reviewed}`)} detail={reviewed === 0 ? say(locale, "everything here is unreviewed beta data", "すべて未レビューのベータデータです") : ""} tone={reviewed === 0 ? "warn" : undefined} />
    </dl>
    <CatalogueEntry locale={locale} go={go} />
    <div className="ch-visuals">
      <section className="ch-panel" aria-labelledby="ch-when"><h2 id="ch-when">{say(locale, "When the data was collected", "データを集めた時期")}</h2>
        <Timeline summary={summary} locale={locale} active={family} onPick={(f) => { setFamily(f); setProject(null); }} />
        <LaterCasts summary={summary} last={lastCast} locale={locale} go={go} /></section>
      <section className="ch-panel" aria-labelledby="ch-where"><h2 id="ch-where">{say(locale, "Where", "場所")}</h2>
        <CatalogueMap layers={layers} locale={locale} label={say(locale, "Map of where the catalogue data was collected", "カタログのデータを集めた場所の地図")} onPick={(key) => { setFamily("edna_metabarcoding"); setProject(key); setQuery(""); }} />
        <ul className="ch-legend">
          <li><span className="ch-swatch ch-edna" />{say(locale, `eDNA sampling: ${layers.sites.length} points, one per position and project (size = samples). Click one to list its project.`, `環境DNAの採水：${layers.sites.length}点（位置とプロジェクトごとに1点、大きさ＝試料数）。クリックでそのプロジェクトを表示`)}</li>
          <li><span className="ch-swatch ch-sst ch-box" />{say(locale, "Sea-temperature area", "海面水温の区画")}</li>
          <li><span className="ch-swatch ch-ctd ch-ring" />{say(locale, "CTD: Onagawa Bay, approximate (no coordinates in the data)", "CTD：女川湾（おおよそ。データに座標なし）")}</li>
          {families.includes("metagenome") && <li><span className="ch-swatch ch-metagenome" />{say(locale, "Metagenome: no coordinates in the catalogue, not shown", "メタゲノム：カタログに座標がないため表示なし")}</li>}
        </ul></section>
    </div>

    <section className="ch-list" aria-labelledby="ch-all">
      <div className="ch-list-heading"><h2 id="ch-all">{say(locale, "All datasets", "すべてのデータセット")}</h2><span role="status">{say(locale, `${shown.length} of ${all.length}`, `${all.length} 件中 ${shown.length} 件`)}</span></div>
      <div className="ch-controls">
        <div className="ch-chips" role="group" aria-label={say(locale, "Show source", "表示するデータの種類")}>
          {(["all", ...families] as const).map((f) => <button key={f} aria-pressed={family === f} className={f === "all" ? "" : `ch-chip-${FAMILY_CLASS[f]}`} onClick={() => { setFamily(f); setProject(null); }}>{f !== "all" && <span className={`ch-dot ch-${FAMILY_CLASS[f]}`} aria-hidden="true" />}{f === "all" ? say(locale, "All", "すべて") : familyName(f, locale)}</button>)}
        </div>
        <label className="ch-search"><Search size={16} aria-hidden="true" /><span className="sr-only">{say(locale, "Search datasets", "データセットを検索")}</span><input value={query} maxLength={200} onChange={(event) => setQuery(event.target.value)} placeholder={say(locale, "Search by name or project", "名前やプロジェクトで検索")} />{query && <button className="icon-button" aria-label={say(locale, "Clear search", "検索を消去")} onClick={() => setQuery("")}><X size={14} /></button>}</label>
      </div>
      {project && <p className="ch-active">{say(locale, "Project", "プロジェクト")}: <strong>{project}</strong> <button className="text-button" onClick={() => setProject(null)}><X size={13} />{say(locale, "Show all", "すべて表示")}</button></p>}
      {!groups.length ? <div className="ch-notice"><strong>{say(locale, "No datasets match", "一致するデータセットはありません")}</strong>{filtered && <button className="text-button" onClick={() => { setFamily("all"); setProject(null); setQuery(""); }}>{say(locale, "Clear filters", "絞り込みを解除")}</button>}</div>
        : groups.map((group) => <FamilyBlock key={group.family} group={group} locale={locale} go={go} open={filtered} />)}
      {!filtered && <MyDatasets mine={mine} locale={locale} />}
    </section>

    {chatOnly.length > 0 && <aside className="ch-footnote"><Info size={16} aria-hidden="true" /><div><strong>{say(locale, "Also used by Ask OCEAN, but not in this catalogue", "「OCEANに質問」で使うが、このカタログにないデータ")}</strong>
      <ul>{chatOnly.map((entry) => { const url = sourceRecordUrl(entry.id); return <li key={entry.id}>{url ? <a href={url} onClick={(event) => { event.preventDefault(); go(url); }}>{entry.title[locale]}</a> : entry.title[locale]}</li>; })}</ul></div></aside>}
  </>;
}

function Stat({ label, value, detail, tone }: { label: string; value: string; detail?: string; tone?: "warn" }) {
  return <div className={`ch-stat ${tone === "warn" ? "is-warn" : ""}`}><dt>{label}</dt><dd><strong>{value}</strong>{detail && <span>{detail}</span>}</dd></div>;
}

/** The records of each source in each month, for the sources that count them. */
export function monthTable(groups: FamilyGroup[], locale: Locale): { head: string[]; rows: string[][] } {
  const counted = groups.map((g) => {
    const months = new Map<string, number>();
    for (const d of g.datasets) for (const [month, count] of d.months) months.set(month, (months.get(month) ?? 0) + count);
    return { name: familyName(g.family, locale), months };
  }).filter((g) => g.months.size);
  return { head: [say(locale, "Month", "月"), ...counted.map((g) => g.name)],
    rows: [...new Set(counted.flatMap((g) => [...g.months.keys()]))].sort().map((month) => [formatPoint(month, locale), ...counted.map((g) => String(g.months.get(month) ?? "–"))]) };
}

/** One row per source: the full period as a bar, with each recorded month marked by how many records it holds. */
export function Timeline({ summary, locale, active, onPick, only }: { summary: CatalogueSummary; locale: Locale; active?: Family | "all"; onPick?: (family: Family) => void; only?: SummaryDataset[] }) {
  const datasets = only ?? summary.datasets;
  const rows = groupSummary(summary, datasets).filter((g) => g.period);
  if (!rows.length) return <p className="ch-caption">{say(locale, "No collection dates are recorded.", "収集日の記録はありません。")}</p>;
  const start = Math.floor(Math.min(...rows.map((r) => yearValue(r.period!.start))));
  const end = Math.ceil(Math.max(...rows.map((r) => yearValue(r.period!.end, true))));
  const x = (value: number) => `${((value - start) / (end - start)) * 100}%`;
  const years = Array.from({ length: end - start + 1 }, (_, i) => start + i);
  return <div className="ch-timeline">
    {rows.map((row) => <TimelineRow key={row.family} row={row} locale={locale} x={x} span={end - start} active={!active || active === "all" || active === row.family} picked={active === row.family} onPick={onPick} />)}
    <div className="ch-axis" aria-hidden="true"><span />{<div className="ch-axis-track">{years.map((year) => <span key={year} style={{ left: x(year) }}>{year % 2 === 0 || years.length < 8 ? year : ""}</span>)}</div>}</div>
    <Numbers title={say(locale, "Records per month", "月ごとの記録数")} locale={locale} {...monthTable(rows, locale)} />
  </div>;
}

/** The station pages and the chat use newer CTD files than the catalogue's own dataset: say so while theirs go on longer. */
export function LaterCasts({ summary, last, locale, go }: { summary: CatalogueSummary; last: string | null; locale: Locale; go: (url: string) => void }) {
  const end = groupSummary(summary, summary.datasets).find((g) => g.family === "ctd")?.period?.end;
  if (!last || !end || last.slice(0, 7) <= end.slice(0, 7)) return null;
  const pages = <a href={stationsUrl()} onClick={(event) => { if (event.metaKey || event.ctrlKey || event.shiftKey) return; event.preventDefault(); go(stationsUrl()); }}>{say(locale, "CTD stations", "CTD観測点")}</a>;
  return <p className="ch-caption">{locale === "en" ? <>CTD: this catalogue’s dataset. {pages} and Ask OCEAN have casts up to {formatPoint(last, locale)}.</>
    : <>CTD：このカタログのデータセットの期間です。{pages}と「OCEANに質問」には{formatPoint(last, locale)}までの観測があります。</>}</p>;
}

function TimelineRow({ row, locale, x, span, active, picked, onPick }: { row: FamilyGroup; locale: Locale; x: (v: number) => string; span: number; active: boolean; picked: boolean; onPick?: (family: Family) => void }) {
  const months = new Map<string, number>();
  for (const d of row.datasets) for (const [month, count] of d.months) months.set(month, (months.get(month) ?? 0) + count);
  const peak = Math.max(1, ...months.values());
  const period = row.period as Period;
  const left = yearValue(period.start), right = yearValue(period.end, true);
  const label: ReactNode = <><span className={`ch-dot ch-${FAMILY_CLASS[row.family]}`} aria-hidden="true" />{familyName(row.family, locale)}</>;
  return <div className={`ch-row ch-${FAMILY_CLASS[row.family]} ${active ? "" : "is-dim"}`}>
    {onPick ? <button className="ch-row-label" aria-pressed={picked} onClick={() => onPick(row.family)}>{label}</button> : <span className="ch-row-label">{label}</span>}
    <div className="ch-track" role="img" aria-label={`${familyName(row.family, locale)}: ${formatPeriod(period, locale)}`}>
      <span className={`ch-span ${months.size ? "" : "is-daily"}`} style={{ left: x(left), width: `calc(${x(right)} - ${x(left)})` }} />
      {[...months].map(([month, count]) => { const at = yearValue(month); return <span key={month} className="ch-month" aria-hidden="true" title={`${month}: ${count}`}
        style={{ left: x(at), width: `max(2px, ${100 / (span * 12)}%)`, opacity: 0.25 + 0.75 * Math.sqrt(count / peak) }} />; })}
    </div>
    <span className="ch-row-period">{formatPeriod(period, locale)}</span>
  </div>;
}

function FamilyBlock({ group, locale, go, open }: { group: FamilyGroup; locale: Locale; go: (url: string) => void; open: boolean }) {
  const cls = FAMILY_CLASS[group.family];
  const names = distinctNames(group.datasets, locale);
  return <section className={`ch-family ch-${cls}`}>
    <header><span className={`ch-dot ch-${cls}`} aria-hidden="true" /><h3>{familyName(group.family, locale)}</h3>
      <span className="ch-family-meta">{formatPeriod(group.period, locale)} · {say(locale, `${group.datasets.length} ${group.datasets.length === 1 ? "dataset" : "datasets"}`, `${group.datasets.length} データセット`)}</span></header>
    {group.projects.length ? <ul className="ch-projects">{group.projects.map((p) => <li key={p.project}><details open={open || group.projects.length === 1}>
      <summary><ChevronRight size={15} className="ch-caret" aria-hidden="true" /><span className="ch-name"><strong>{p.project || say(locale, "Project not recorded", "プロジェクト不明")}</strong><span>{formatPeriod(p.period, locale)} · {say(locale, `${p.samples - p.controls} samples`, `${p.samples - p.controls} 試料`)}{p.controls ? say(locale, ` + ${p.controls} controls`, ` ＋対照 ${p.controls}`) : ""} · {say(locale, `${p.sites} sites`, `${p.sites} 地点`)}</span></span><span className="ch-count">{say(locale, `${p.datasets.length} ${p.datasets.length === 1 ? "dataset" : "datasets"}`, `${p.datasets.length} データセット`)}</span></summary>
      <ul className="ch-datasets">{p.datasets.map((d) => <DatasetRow key={d.id} dataset={d} name={names.get(d.id)!} locale={locale} go={go} />)}</ul></details></li>)}</ul>
      : <ul className="ch-datasets">{group.datasets.map((d) => <DatasetRow key={d.id} dataset={d} name={names.get(d.id)!} locale={locale} go={go} />)}</ul>}
  </section>;
}

function DatasetRow({ dataset, name, locale, go }: { dataset: SummaryDataset; name: string; locale: Locale; go: (url: string) => void }) {
  const url = datasetUrl(dataset);
  const review = reviewState(dataset.snapshot_id, dataset.review);
  return <li><a href={url} onClick={(event) => { if (event.metaKey || event.ctrlKey || event.shiftKey) return; event.preventDefault(); go(url); }}>
    <Database size={17} aria-hidden="true" />
    <span className="ch-name"><strong>{name}</strong><span>{formatPeriod(dataset.period, locale)} · {recordSummary(dataset, locale)}</span></span>
    <span className={`ch-status ${review !== "none" ? "is-ok" : ""}`}>{reviewLabel(review, locale)}</span>
    <ChevronRight size={16} aria-hidden="true" /></a></li>;
}
