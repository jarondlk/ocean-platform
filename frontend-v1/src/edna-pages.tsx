"use client";
/** eDNA sampling sites and taxa in the Context Catalog: lists, one page per site and one per taxon. Computed from the data, no model involved. */
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { ArrowLeft, Columns2, MapPin, MessageSquare, RotateCcw, Search, Waves } from "lucide-react";
import { stationsUrl } from "./ctd-model";
import type { CatalogueClient } from "./catalogue-service";
import { CatalogueMap, type MapLayers } from "./catalogue-map";
import { CountColumns, ShareColumns, TemperatureChart, Wide } from "./edna-charts";
import { compareUrl, formatDay, formatMonth, matches, monthName, monthRange, number, ownSitePlaces, parseMySite, percent, rankLabel, say, siteUrl, sitesUrl, span, taxaUrl, taxonUrl,
  type EdnaCoverage, type EdnaSitePage, type EdnaSiteRow, type EdnaTaxonPage, type EdnaTaxonRow } from "./edna-model";
import { MyTaxon, OwnLoggers, OwnSource, openOwnSite, ownPlaces, OwnSwitch, OwnSites, useOwn } from "./edna-own";
import type { Locale } from "./model";
import { datasetUrl, satelliteSource, utcDays, type MyDataClient } from "./my-data";
import { openElsewhere, useRefocus } from "./page-hooks";
import "./catalogue-home.css";
import "./edna.css";

export type Go = (url: string) => void;
type Load<T> = { status: "loading" } | { status: "error" } | { status: "missing" } | { status: "ready"; value: T };
const LIST_LIMIT = 200;

export function useLoad<T>(load: ((signal: AbortSignal) => Promise<T>) | undefined, key: string): Load<T> & { retry: () => void } {
  const [state, setState] = useState<Load<T>>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!load) { setState({ status: "error" }); return; }
    const controller = new AbortController();
    setState({ status: "loading" });
    load(controller.signal).then((value) => setState({ status: "ready", value }), (error) => {
      if (controller.signal.aborted) return;
      setState({ status: (error as { status_code?: number })?.status_code === 404 ? "missing" : "error" });
    });
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, attempt]);
  return { ...state, retry: () => setAttempt((n) => n + 1) };
}

export function link(go: Go, url: string, children: ReactNode, className?: string) {
  return <a className={className} href={url} onClick={(event) => { if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return; event.preventDefault(); go(url); }}>{children}</a>;
}

export function Back({ go, url, label }: { go: Go; url: string; label: string }) {
  return link(go, url, <><ArrowLeft size={15} aria-hidden="true" />{label}</>, "text-button cd-back");
}

export function Status<T>({ state, locale, missing }: { state: Load<T> & { retry: () => void }; locale: Locale; missing: string }) {
  if (state.status === "loading") return <div className="ch-notice" role="status"><span className="ch-spinner" aria-hidden="true" /><strong>{say(locale, "Loading…", "読み込み中…")}</strong></div>;
  if (state.status === "missing") return <div className="ch-notice" role="alert"><strong>{missing}</strong></div>;
  return <div className="ch-notice ch-notice-error" role="alert"><div><strong>{say(locale, "This page couldn't be loaded", "このページを読み込めませんでした")}</strong><p>{say(locale, "Try again in a moment.", "少し待ってから再試行してください。")}</p></div>
    <div className="ch-notice-actions"><button className="button primary" onClick={state.retry}><RotateCcw size={15} aria-hidden="true" />{say(locale, "Try again", "再試行")}</button></div></div>;
}

function Coverage({ coverage, locale }: { coverage: EdnaCoverage; locale: Locale }) {
  return <p className="ep-more">{say(locale,
    `${number(coverage.samples, locale)} samples at ${number(coverage.sites, locale)} named sites, ${span(coverage.first, coverage.last, locale)}. Negative controls are left out. 177 samples were sequenced twice and count twice.`,
    `${span(coverage.first, coverage.last, locale)}、${number(coverage.sites, locale)} の地点名で ${number(coverage.samples, locale)} 試料。陰性対照は除いています。177試料は2回シーケンスされ、2件と数えています。`)}</p>;
}

/** `found`: how many rows the list below holds now, said to screen readers as it changes. */
export function SearchBox({ value, onChange, label, found, locale }: { value: string; onChange: (v: string) => void; label: string; found: number; locale: Locale }) {
  return <><label className="ep-search"><Search size={15} aria-hidden="true" /><input type="search" value={value} onChange={(e) => onChange(e.target.value)} aria-label={label} placeholder={label} /></label>
    <span className="sr-only" role="status">{found ? say(locale, `${number(found, locale)} in the list`, `一覧に${number(found, locale)}件`) : say(locale, "Nothing found", "見つかりませんでした")}</span></>;
}

export { Wide };

function siteLayers(sites: { id: string; name: string; lat: number | null; lon: number | null; samples: number }[], locale: Locale, label?: (s: { name: string; samples: number }) => string): MapLayers {
  return { areas: [], places: [], sites: sites.filter((s) => s.lat != null && s.lon != null).map((s) => ({
    lat: s.lat!, lon: s.lon!, count: s.samples, key: s.id,
    label: label ? label(s) : say(locale, `${s.name}: ${s.samples} samples`, `${s.name}：${s.samples} 試料`) })) };
}

/** Entry cards on the catalogue overview. */
export function CatalogueEntry({ locale, go }: { locale: Locale; go: Go }) {
  return <nav className="ep-entry ep-entry-four" aria-label={say(locale, "Explore the data", "データを探す")}>
    {link(go, sitesUrl(), <strong><MapPin size={15} aria-hidden="true" />{say(locale, "eDNA sampling sites", "環境DNAの採水地点")}</strong>)}
    {link(go, taxaUrl(), <strong><Search size={15} aria-hidden="true" />{say(locale, "Species and other taxa", "種とその他の分類群")}</strong>)}
    {link(go, compareUrl("sites"), <strong><Columns2 size={15} aria-hidden="true" />{say(locale, "Compare two sites or two taxa", "2つの地点・分類群を比較")}</strong>)}
    {link(go, stationsUrl(), <strong><Waves size={15} aria-hidden="true" />{say(locale, "CTD stations", "CTD観測点")}</strong>)}
  </nav>;
}

export function EdnaSites({ client, mine, locale, go }: { client: CatalogueClient; mine?: MyDataClient; locale: Locale; go: Go }) {
  const state = useLoad(client.ednaSites && ((s) => client.ednaSites!(s)), "sites");
  const [query, setQuery] = useState("");
  const own = useOwn(mine);
  const rows = useMemo(() => state.status === "ready" ? state.value.sites.filter((s) => matches(`${s.name} ${s.codes.join(" ")} ${s.projects.join(" ")}`, query)) : [], [state, query]);
  const mySites = useMemo(() => own.shown ? own.sites.filter((s) => matches(`${s.site} ${s.dataset_name}`, query)) : [], [own.shown, own.sites, query]);
  const places = useMemo(() => ownSitePlaces(mySites, locale), [mySites, locale]);
  const layers = useMemo(() => ({ ...siteLayers(rows, locale), places }), [rows, locale, places]);
  return <section className="catalogue-home ep-page" aria-label={say(locale, "eDNA sampling sites", "環境DNAの採水地点")}>
    <Back go={go} url="/?view=catalogue" label={say(locale, "Context Catalog", "コンテキストカタログ")} />
    <header className="cd-heading"><h1>{say(locale, "eDNA sampling sites", "環境DNAの採水地点")}</h1></header>
    {state.status !== "ready" ? <Status state={state} locale={locale} missing="" /> : <>
      <Coverage coverage={state.value.coverage} locale={locale} />
      <section className="ch-panel"><h2>{say(locale, "Map", "地図")}</h2><CatalogueMap layers={layers} locale={locale} height={380} onPick={(id) => go(siteUrl(id))}
        label={say(locale, "Map of eDNA sampling sites; select a site to open its page", "環境DNAの採水地点の地図。地点を選ぶとそのページを開きます")} />
        <p className="ch-caption">{say(locale, "Circle size shows the number of samples. Positions are the centres of cells of about 9 × 11 km, so nearby sites can overlap. Sites without coordinates are only in the list.", "円の大きさは試料数です。座標は約9 × 11 kmのセルの中心なので、近くの地点が重なることがあります。座標のない地点は一覧のみに表示されます。")}</p></section>
      <SearchBox value={query} onChange={setQuery} found={rows.length + mySites.length} locale={locale} label={say(locale, "Search sites by name, code or project", "地点名・コード・プロジェクトで検索")} />
      <OwnSwitch own={own} locale={locale} label={say(locale, "Also show my sites", "自分の地点も表示")} />
      {own.shown && <OwnSites rows={mySites} onMap={places.length} locale={locale} go={go} />}
      {own.shown && <h2 className="ep-group">{say(locale, "OCEAN's sites", "OCEANの地点")}</h2>}
      <SiteTable rows={rows} locale={locale} go={go} />
    </>}
  </section>;
}

function SiteTable({ rows, locale, go }: { rows: EdnaSiteRow[]; locale: Locale; go: Go }) {
  const [all, setAll] = useState(false), refocus = useRefocus(), limit = all ? rows.length : LIST_LIMIT;
  if (!rows.length) return <p className="ep-more">{say(locale, "No site matches this search.", "検索に一致する地点はありません。")}</p>;
  return <><Wide id="ep-sites" label={say(locale, "eDNA sampling sites", "環境DNAの採水地点")}><table className="ep-table ep-site-table"><thead><tr><th scope="col">{say(locale, "Site", "地点")}</th><th scope="col" className="num">{say(locale, "Samples", "試料")}</th><th scope="col" className="num">{say(locale, "Taxa", "分類群")}</th><th scope="col">{say(locale, "Sampled", "採水期間")}</th><th scope="col">{say(locale, "Project", "プロジェクト")}</th></tr></thead>
    <tbody>{rows.slice(0, limit).map((s) => <tr key={s.id}><td>{link(go, siteUrl(s.id), s.name)}</td><td className="num">{number(s.samples, locale)}</td><td className="num">{number(s.taxa, locale)}</td><td>{span(s.first, s.last, locale)}</td><td>{s.projects.join(", ")}</td></tr>)}</tbody></table></Wide>
    {rows.length > limit && <p className="ep-more">{say(locale, `Showing ${LIST_LIMIT} of ${rows.length}. Search to narrow the list.`, `${rows.length} 件中 ${LIST_LIMIT} 件を表示。検索で絞り込めます。`)} <button type="button" className="text-button" onClick={() => { refocus("ep-sites"); setAll(true); }}>{say(locale, "Show all", "すべて表示")}</button></p>}</>;
}

export function EdnaSite({ client, mine, locale, go, id, onAsk }: { client: CatalogueClient; mine?: MyDataClient; locale: Locale; go: Go; id: string; onAsk?: (question: string) => void }) {
  const own = parseMySite(id) !== null;
  const state = useLoad<EdnaSitePage>(own ? () => openOwnSite(mine, id) : client.ednaSite && ((s) => client.ednaSite!(id, s)), `site:${id}`);
  // An own site's address is a key, not a name to show.
  const title = !own ? id : state.status === "ready" ? state.value.name : say(locale, "Your site", "自分の地点");
  return <section className="catalogue-home ep-page" aria-label={title}>
    <Back go={go} url={sitesUrl()} label={say(locale, "All sampling sites", "すべての採水地点")} />
    {state.status !== "ready" ? <><header className="cd-heading"><h1>{title}</h1></header><Status state={state} locale={locale} missing={own ? say(locale, "This site isn't available. Its dataset may be turned off or deleted.", "この地点は利用できません。データセットがオフになっているか、削除された可能性があります。") : say(locale, "This site is not in the eDNA data.", "この地点は環境DNAデータにありません。")} /></>
      : <SiteView page={state.value} locale={locale} go={go} onAsk={onAsk} />}
  </section>;
}

export function SiteView({ page, locale, go, onAsk }: { page: EdnaSitePage; locale: Locale; go: Go; onAsk?: (q: string) => void }) {
  const [query, setQuery] = useState("");
  const months = monthRange(page.samples_by_month);
  const taxa = page.taxa_found.filter((t) => matches(`${t.name} ${t.family ?? ""}`, query));
  const layers = useMemo(() => siteLayers([page], locale), [page, locale]);
  const sst = satelliteSource(page.sst_source);
  return <>
    <header className="cd-heading"><span className="ch-tag ch-edna"><span className="ch-dot ch-edna" aria-hidden="true" />{page.own ? say(locale, "My data", "マイデータ") : say(locale, "eDNA sampling site", "環境DNAの採水地点")}{page.codes.length ? ` · ${page.codes.join(", ")}` : ""}</span>
      <h1>{page.name}</h1></header>
    <dl className="cd-facts">
      <div><dt>{say(locale, "Samples", "試料")}</dt><dd>{number(page.samples, locale)}</dd></div>
      <div><dt>{say(locale, "Taxa detected", "検出された分類群")}</dt><dd>{number(page.taxa, locale)}</dd></div>
      <div><dt>{say(locale, "Sampled", "採水期間")}</dt><dd>{span(page.first, page.last, locale)}</dd></div>
      <div><dt>{say(locale, "Project", "プロジェクト")}</dt><dd>{page.projects.join(", ") || "—"}</dd></div>
    </dl>
    {page.own && <OwnSource dataset={page.own.dataset} name={page.own.name} method={page.own.method} collectedBy={page.own.collectedBy} unmatched={page.own.unmatched} locale={locale} />}
    <p className="ch-caption">{utcDays(locale, !!page.own)}</p>
    <div className="ep-actions">{link(go, compareUrl("sites", page.id), <><Columns2 size={15} aria-hidden="true" />{say(locale, "Compare with another site", "別の地点と比較")}</>, "button secondary")}
      {onAsk && !page.own && <button className="button secondary" onClick={() => onAsk(say(locale, `What fish were detected at ${page.name}, and how did that change over time?`, `${page.name}で検出された魚と、その時間的な変化を教えてください。`))}><MessageSquare size={15} aria-hidden="true" />{say(locale, "Ask OCEAN about this site", "この地点についてOCEANに質問")}</button>}</div>
    <div className="ch-visuals">
      <section className="ch-panel"><h2>{say(locale, "Samples per month", "月ごとの試料数")}</h2>
        <CountColumns rows={months.map((m) => ({ key: m.month, label: formatMonth(m.month, locale), value: m.samples }))} unit={say(locale, "samples", "試料")} locale={locale}
          title={say(locale, "Samples per month; gaps are months without sampling", "月ごとの試料数。空白は採水のない月")} firstLabel={months.length ? formatMonth(months[0].month, locale) : ""} lastLabel={months.length ? formatMonth(months[months.length - 1].month, locale) : ""} /></section>
      <section className="ch-panel"><h2>{say(locale, "Where", "場所")}</h2>{layers.sites.length ? <CatalogueMap layers={layers} locale={locale} height={260} label={say(locale, `Map of ${page.name}`, `${page.name}の地図`)} />
        : <p className="ch-caption">{say(locale, "No coordinates were recorded for this site.", "この地点の座標は記録されていません。")}</p>}</section>
    </div>
    <section className="ch-panel"><h2>{say(locale, "Water temperature", "水温")}</h2>
      <TemperatureChart points={page.temperature.map((p) => ({ date: p.date, water: p.water_temp_c, sst: p.sst_c }))} locale={locale} title={say(locale, `Temperature at ${page.name} on each sampling day`, `${page.name}の各採水日の水温`)}
        sstLabel={page.own && page.sst_source ? say(locale, `Satellite sea-surface temperature (${sst.name}) for that day`, `その日の衛星海面水温（${sst.name}）`) : undefined} />
      {page.own && <p className="ch-caption">{page.temperature.some((p) => p.sst_c != null) ? say(locale, `Satellite temperature is from the nearest sea cell within about ${sst.reach} km, and can differ from the water at your sampling spot, especially in bays and rivers.`, `衛星海面水温は約${sst.reach} km以内で最も近い海の値です。特に湾や河川では、採水場所の水温と異なることがあります。`)
        : <>{say(locale, "Satellite temperature can be looked up on the page of ", "衛星海面水温はデータセットのページで取得できます：")}{link(openElsewhere, datasetUrl(page.own.dataset), page.own.name)}{say(locale, ".", "")}</>}</p>}</section>
    <OwnLoggers page={page} locale={locale} />
    <section className="ch-panel"><h2>{say(locale, "Taxa detected here", "この地点で検出された分類群")}</h2>
      {page.own && <p className="ep-note">{say(locale, "Names without a link don't match OCEAN's.", "リンクのない種名は、OCEANの種名と一致していません。")}</p>}
      <div style={{ margin: "12px 0" }}><SearchBox value={query} onChange={setQuery} found={taxa.length} locale={locale} label={say(locale, "Search by scientific name or family", "学名・科名で検索")} /></div>
      {taxa.length ? <Wide label={say(locale, "Taxa detected here", "この地点で検出された分類群")}><table className="ep-table"><thead><tr><th scope="col">{say(locale, "Scientific name", "学名")}</th><th scope="col">{say(locale, "Family", "科")}</th><th scope="col" className="num">{say(locale, "Samples with it", "検出試料")}</th><th scope="col">{say(locale, "First and last detected", "初検出・最終検出")}</th></tr></thead>
        <tbody>{taxa.slice(0, LIST_LIMIT).map((t) => <tr key={`${t.own ? "own:" : ""}${t.name}`}><td>{t.own ? <span className="ep-sci">{t.name}</span> : link(go, taxonUrl(t.name), <span className="ep-sci">{t.name}</span>)}{t.rank && t.rank !== "species" && <span className="ep-rank">{rankLabel(t.rank, locale)}</span>}</td><td>{t.family ?? "—"}</td>
          <td className="num">{number(t.samples_detected, locale)} / {number(page.samples, locale)} ({percent(t.share, locale)})</td><td>{span(t.first, t.last, locale)}</td></tr>)}</tbody></table></Wide>
        : <p className="ep-more">{say(locale, "No taxon matches this search.", "検索に一致する分類群はありません。")}</p>}
      {taxa.length > LIST_LIMIT && <p className="ep-more">{say(locale, `Showing ${LIST_LIMIT} of ${taxa.length}. Search to narrow the list.`, `${taxa.length} 件中 ${LIST_LIMIT} 件を表示。検索で絞り込めます。`)}</p>}
    </section>
    {!page.own && <Limits page={page} locale={locale} />}
  </>;
}

export function Limits({ page, locale }: { page: { limits: string[]; sources: { name: string; url: string | null }[] }; locale: Locale }) {
  return <details className="cd-technical"><summary>{say(locale, "Sources and limits", "出典と制約")}</summary>
    <ul className="ep-limits">{page.sources.map((s) => <li key={s.name}>{s.url ? <a href={s.url} target="_blank" rel="noopener noreferrer">{s.name}</a> : s.name}</li>)}</ul>
    {locale === "ja" && page.limits.length > 0 && <p className="ep-more">{"以下の制約は英語で記載しています。"}</p>}
    <ul className="ep-limits">{page.limits.map((l) => <li key={l}>{l}</li>)}</ul></details>;
}

export function EdnaTaxa({ client, locale, go }: { client: CatalogueClient; locale: Locale; go: Go }) {
  const state = useLoad(client.ednaTaxa && ((s) => client.ednaTaxa!(s)), "taxa");
  const [query, setQuery] = useState("");
  const [speciesOnly, setSpeciesOnly] = useState(false);
  const rows = useMemo(() => state.status === "ready" ? state.value.taxa.filter((t) => (!speciesOnly || t.rank === "species") && matches(`${t.name} ${t.family ?? ""} ${t.order ?? ""} ${t.genus ?? ""}`, query)) : [], [state, query, speciesOnly]);
  return <section className="catalogue-home ep-page" aria-label={say(locale, "Species and other taxa", "種とその他の分類群")}>
    <Back go={go} url="/?view=catalogue" label={say(locale, "Context Catalog", "コンテキストカタログ")} />
    <header className="cd-heading"><h1>{say(locale, "Species and other taxa", "種とその他の分類群")}</h1></header>
    {state.status !== "ready" ? <Status state={state} locale={locale} missing="" /> : <>
      <Coverage coverage={state.value.coverage} locale={locale} />
      <div className="ep-actions" style={{ alignItems: "center" }}><SearchBox value={query} onChange={setQuery} found={rows.length} locale={locale} label={say(locale, "Search by scientific name, genus, family or order", "学名・属・科・目で検索")} />
        <label className="ep-more" style={{ display: "inline-flex", alignItems: "center", gap: 6, minHeight: 44 }}><input type="checkbox" checked={speciesOnly} onChange={(e) => setSpeciesOnly(e.target.checked)} />{say(locale, "Species only", "種のみ")}</label></div>
      {rows.length ? <Wide label={say(locale, "Species and other taxa", "種とその他の分類群")}><table className="ep-table"><thead><tr><th scope="col">{say(locale, "Scientific name", "学名")}</th><th scope="col">{say(locale, "Family", "科")}</th><th scope="col" className="num">{say(locale, "Samples with it", "検出試料")}</th><th scope="col" className="num">{say(locale, "Sites", "地点")}</th><th scope="col">{say(locale, "Detected", "検出期間")}</th></tr></thead>
        <tbody>{rows.slice(0, LIST_LIMIT).map((t) => <TaxonRow key={t.name} row={t} locale={locale} go={go} />)}</tbody></table></Wide>
        : <p className="ep-more">{say(locale, "No taxon matches this search.", "検索に一致する分類群はありません。")}</p>}
      {rows.length > LIST_LIMIT && <p className="ep-more">{say(locale, `Showing ${LIST_LIMIT} of ${rows.length}. Search to narrow the list.`, `${rows.length} 件中 ${LIST_LIMIT} 件を表示。検索で絞り込めます。`)}</p>}
    </>}
  </section>;
}

function TaxonRow({ row, locale, go }: { row: EdnaTaxonRow; locale: Locale; go: Go }) {
  return <tr><td>{link(go, taxonUrl(row.name), <span className="ep-sci">{row.name}</span>)}{row.rank !== "species" && <span className="ep-rank">{rankLabel(row.rank, locale)}</span>}</td><td>{row.family ?? "—"}</td>
    <td className="num">{number(row.samples_detected, locale)} ({percent(row.share, locale)})</td><td className="num">{number(row.sites, locale)}</td><td>{span(row.first, row.last, locale)}</td></tr>;
}

export function EdnaTaxon({ client, mine, locale, go, name, onAsk }: { client: CatalogueClient; mine?: MyDataClient; locale: Locale; go: Go; name: string; onAsk?: (question: string) => void }) {
  const state = useLoad(client.ednaTaxon && ((s) => client.ednaTaxon!(name, s)), `taxon:${name}`);
  return <section className="catalogue-home ep-page" aria-label={name}>
    <Back go={go} url={taxaUrl()} label={say(locale, "All taxa", "すべての分類群")} />
    {state.status !== "ready" ? <><header className="cd-heading"><h1 className="ep-sci">{name}</h1></header><Status state={state} locale={locale} missing={say(locale, "This taxon is not in the eDNA data.", "この分類群は環境DNAデータにありません。")} /></>
      : <TaxonView page={state.value} mine={mine} locale={locale} go={go} onAsk={onAsk} />}
  </section>;
}

export function TaxonView({ page, mine, locale, go, onAsk }: { page: EdnaTaxonPage; mine?: MyDataClient; locale: Locale; go: Go; onAsk?: (q: string) => void }) {
  const own = useOwn(mine);
  const [all, setAll] = useState(false), refocus = useRefocus(), limit = all ? page.sites_detected.length : LIST_LIMIT;
  const found = useLoad(own.shown ? own.taxon(page.name) : undefined, `own:${page.name}:${own.shown}`);
  const places = useMemo(() => own.shown && found.status === "ready" ? ownPlaces(found.value, locale) : [], [own.shown, found, locale]);
  const layers = useMemo(() => ({ ...siteLayers(page.sites_detected.map((s) => ({ ...s, samples: s.detected })), locale,
    (s) => say(locale, `${s.name}: detected in ${s.samples} samples`, `${s.name}：${s.samples} 試料で検出`)), places }), [page, locale, places]);
  const lineage = [page.class, page.order, page.family, page.genus].filter(Boolean).join(" › ");
  return <>
    <header className="cd-heading"><span className="ch-tag ch-edna"><span className="ch-dot ch-edna" aria-hidden="true" />{rankLabel(page.rank, locale)}{lineage ? ` · ${lineage}` : ""}</span>
      <h1 className="ep-sci">{page.name}</h1></header>
    {page.rank !== "species" && <p className="cd-warning">{say(locale, `Identified to ${rankLabel(page.rank, "en").toLowerCase()} only: these detections could be one of several species. Detections identified further, for example to a species, are counted under that name and not here.`, `${rankLabel(page.rank, "ja")}までの同定です。複数の種のいずれかである可能性があります。種などさらに詳しく同定された検出は、その名前で数え、ここには含めていません。`)}</p>}
    <dl className="cd-facts">
      <div><dt>{say(locale, "Samples with it", "検出試料")}</dt><dd>{number(page.samples_detected, locale)} / {number(page.samples_total, locale)} ({percent(page.share, locale)})</dd></div>
      <div><dt>{say(locale, "Sites", "地点")}</dt><dd>{number(page.sites, locale)}</dd></div>
      <div><dt>{say(locale, "First detected", "初検出")}</dt><dd>{formatDay(page.first, locale)}</dd></div>
      <div><dt>{say(locale, "Last detected", "最終検出")}</dt><dd>{formatDay(page.last, locale)}</dd></div>
    </dl>
    <p className="ep-note">{say(locale, "A detection means DNA was found, not how many fish were there.", "検出はDNAが見つかったことを示し、魚の数ではありません。")}</p>
    <p className="ch-caption">{utcDays(locale, false)}</p>
    <div className="ep-actions">{link(go, compareUrl("taxa", page.name), <><Columns2 size={15} aria-hidden="true" />{say(locale, "Compare with another taxon", "別の分類群と比較")}</>, "button secondary")}
      {onAsk && <button className="button secondary" onClick={() => onAsk(say(locale, `Where and when was ${page.name} detected, and how has that changed?`, `${page.name}はいつどこで検出され、どのように変化しましたか？`))}><MessageSquare size={15} aria-hidden="true" />{say(locale, "Ask OCEAN about this taxon", "この分類群についてOCEANに質問")}</button>}</div>
    <OwnSwitch own={own} locale={locale} label={say(locale, "Also show my data", "自分のデータも表示")} />
    {own.shown && <MyTaxon name={page.name} state={found} locale={locale} go={go} />}
    {own.shown && <h2 className="ep-group">{say(locale, "OCEAN's data", "OCEANのデータ")}</h2>}
    <div className="ch-visuals">
      <section className="ch-panel"><h2>{say(locale, "By year", "年別")}</h2><ShareColumns locale={locale} title={say(locale, `Share of samples with ${page.name}, by year`, `${page.name}が検出された試料の割合（年別）`)}
        columns={page.by_year.map((r) => ({ key: String(r.year), label: String(r.year), samples: r.samples, detected: r.detected, share: r.share }))} /></section>
      <section className="ch-panel"><h2>{say(locale, "By month (all years)", "月別（全年）")}</h2><ShareColumns locale={locale} title={say(locale, `Share of samples with ${page.name}, by calendar month`, `${page.name}が検出された試料の割合（月別）`)}
        columns={page.by_month.map((r) => ({ key: String(r.month), label: monthName(r.month, locale), samples: r.samples, detected: r.detected, share: r.share }))} /></section>
    </div>
    <section className="ch-panel"><h2>{say(locale, "Where it was detected", "検出された場所")}</h2>
      {layers.sites.length || places.length ? <CatalogueMap layers={layers} locale={locale} height={340} onPick={(id) => go(siteUrl(id))} label={say(locale, `Map of sites where ${page.name} was detected; select a site to open it`, `${page.name}が検出された地点の地図。地点を選ぶと開きます`)} /> : null}
      {places.length > 0 && <p className="ch-caption">{say(locale, "Dashed rings are your own sites. They are not in the table below.", "破線の円は自分の地点です。下の表には含まれません。")}</p>}
      <div style={{ marginTop: 12 }}><Wide id="ep-detected" label={say(locale, "Where it was detected", "検出された場所")}><table className="ep-table"><thead><tr><th scope="col">{say(locale, "Site", "地点")}</th><th scope="col" className="num">{say(locale, "Samples with it", "検出試料")}</th><th scope="col">{say(locale, "First and last detected", "初検出・最終検出")}</th></tr></thead>
        <tbody>{page.sites_detected.slice(0, limit).map((s) => <tr key={s.id}><td>{link(go, siteUrl(s.id), s.name)}</td><td className="num">{number(s.detected, locale)} / {number(s.samples, locale)} ({percent(s.share, locale)})</td><td>{span(s.first, s.last, locale)}</td></tr>)}</tbody></table></Wide></div>
      {page.sites_detected.length > limit && <p className="ep-more">{say(locale, `Showing ${LIST_LIMIT} of ${page.sites_detected.length} sites.`, `${page.sites_detected.length} 地点中 ${LIST_LIMIT} 地点を表示。`)} <button type="button" className="text-button" onClick={() => { refocus("ep-detected"); setAll(true); }}>{say(locale, "Show all", "すべて表示")}</button></p>}
    </section>
    <Limits page={page} locale={locale} />
  </>;
}

/** Data release notes for the About page: what each ANEMONE data release added, newest first. */
export function ReleaseNotes({ client, locale, go }: { client: CatalogueClient; locale: Locale; go?: Go }) {
  const state = useLoad(client.releases && ((s) => client.releases!(s)), "releases");
  if (state.status === "loading") return <p className="ep-more" role="status">{say(locale, "Loading the release notes…", "リリースノートを読み込み中…")}</p>;
  if (state.status !== "ready") return <p className="ep-more">{say(locale, "The release notes couldn't be loaded.", "リリースノートを読み込めませんでした。")} <button className="text-button" onClick={state.retry}>{say(locale, "Try again", "再試行")}</button></p>;
  if (!state.value.length) return <p className="ep-more">{say(locale, "No data releases are recorded yet.", "データのリリースはまだ記録されていません。")}</p>;
  return <div className="release-notes">{state.value.map((r) => <article key={r.id} className="release-note">
    <h3>{r.kind === "initial" ? say(locale, `ANEMONE eDNA: first data in OCEAN · ${formatDay(r.released, locale)}`, `ANEMONE環境DNA：OCEANへの最初のデータ · ${formatDay(r.released, locale)}`)
      : say(locale, `ANEMONE eDNA data release · ${formatDay(r.released, locale)}`, `ANEMONE環境DNAデータのリリース · ${formatDay(r.released, locale)}`)}</h3>
    {r.kind === "initial"
      ? <p>{say(locale, `${number(r.added.samples, locale)} samples from ${number(r.added.site_count, locale)} sites, ${span(r.added.first, r.added.last, locale)}, with ${number(r.added.taxon_count, locale)} taxa detected.`,
        `${span(r.added.first, r.added.last, locale)}、${number(r.added.site_count, locale)} 地点の ${number(r.added.samples, locale)} 試料。検出された分類群は ${number(r.added.taxon_count, locale)}。`)}</p>
      : <p>{say(locale, `Added ${number(r.added.samples, locale)} samples${r.added.first ? ` (${span(r.added.first, r.added.last, locale)})` : ""}, ${number(r.added.site_count, locale)} new sites and ${number(r.added.taxon_count, locale)} taxa not detected before.`,
        `${number(r.added.samples, locale)} 試料を追加${r.added.first ? `（${span(r.added.first, r.added.last, locale)}）` : ""}。新しい地点 ${number(r.added.site_count, locale)}、初めて検出された分類群 ${number(r.added.taxon_count, locale)}。`)}</p>}
    {r.kind === "update" && r.added.sites.length > 0 && <p className="release-meta">{say(locale, "New sites", "新しい地点")}: {r.added.sites.map((s, i) => <span key={s}>{i ? ", " : ""}{go ? link(go, siteUrl(s), s) : s}</span>)}{r.added.site_count > r.added.sites.length ? " …" : ""}</p>}
    {r.kind === "update" && r.added.taxa.length > 0 && <p className="release-meta">{say(locale, "Taxa detected for the first time", "初めて検出された分類群")}: {r.added.taxa.map((t, i) => <span key={t}>{i ? ", " : ""}<span className="ep-sci">{go ? link(go, taxonUrl(t), t) : t}</span></span>)}{r.added.taxon_count > r.added.taxa.length ? " …" : ""}</p>}
    <p className="release-meta">{say(locale, `In OCEAN after this release: ${number(r.totals.samples, locale)} samples, ${number(r.totals.sites, locale)} sites, ${number(r.totals.taxa, locale)} taxa, ${span(r.totals.first, r.totals.last, locale)}. Negative controls are not counted.`,
      `このリリース後のOCEAN：${number(r.totals.samples, locale)} 試料、${number(r.totals.sites, locale)} 地点、${number(r.totals.taxa, locale)} 分類群（${span(r.totals.first, r.totals.last, locale)}）。陰性対照は数えていません。`)}</p>
  </article>)}</div>;
}
