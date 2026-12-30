"use client";
/** My data: the person's own datasets. The list, adding one (template, files, check, details, save) and managing one. */
import { useCallback, useEffect, useMemo, useRef, useState, type ChangeEvent, type ReactNode } from "react";
import { ArrowLeft, ChevronRight, CircleAlert, CircleCheck, Download, FileUp, FolderUp, Info, LockKeyhole, Plus, RotateCcw, Trash2, TriangleAlert } from "lucide-react";
import type { Fetcher } from "./runtime";
import type { Locale } from "./model";
import { acceptAll, addUrl, anemoneBundle, createMyDataClient, datasetUrl, examplesText, failureText, fieldName, fileSize, folderText, kindName, listUrl, MAX_FILE, measurementName, placeFrom, problemText, roleName, ROLES, say, TEMPLATES, utcDays,
  type CheckedSite, type ColumnChoices, type Dataset, type DatasetRow, type Details, type Failure, type Kind, type Listing, type Measurement, type MyDataClient, type NameAnswers, type NameRow, type Place, type Folder, type Replacement, type Report, type Role, type Satellite, SATELLITE_SOURCES, satelliteSource } from "./my-data";
import { compareUrl, mySiteId, rankLabel, siteUrl } from "./edna-model";
import { CastPanel } from "./my-data-casts";
import { DateOrder, every, LoggerPanel, SiteName } from "./my-data-loggers";
import { off, openElsewhere, usePageFocus, usePageTitle, useRefocus } from "./page-hooks";
import { aroundJapan, CatalogueMap } from "./catalogue-map";
import "./catalogue-home.css";
import "./edna.css";
import "./my-data.css";

type Go = (url: string) => void;
/** Says what an action did, to screen readers or, with `shown`, to everyone. */
type Tell = (text: string, shown?: boolean) => void;
type Props = { locale: Locale; client: MyDataClient; go: Go; lost: (reason: Failure) => void; tell: Tell; onAsk?: (question: string) => void };
const day = (iso: string | null | undefined, locale: Locale) => iso ? new Intl.DateTimeFormat(locale === "en" ? "en-GB" : "ja-JP", { dateStyle: "medium", ...(iso.length === 10 ? { timeZone: "UTC" } : {}) }).format(new Date(iso)) : "";
const count = (value: number | undefined) => (value ?? 0).toLocaleString("en");

/** `onAsk` opens Ask OCEAN with a question; without it the person has no chat, so nothing about it is shown. */
export function MyData({ locale, fetcher, onAccessLost, onAsk }: { locale: Locale; fetcher: Fetcher; onAccessLost?: () => void; onAsk?: (question: string) => void }) {
  const client = useMemo(() => createMyDataClient(fetcher), [fetcher]);
  const [place, setPlace] = useState<Place>(() => typeof window === "undefined" ? { page: "list" } : placeFrom(window.location.search));
  const [news, setNews] = useState({ text: "", shown: false }), content = useRef<HTMLDivElement>(null);
  // The same sentence twice in a row is only said again if it differs.
  const tell = useCallback<Tell>((text, shown = false) => setNews(now => ({ text: now.text === text ? `${text}\u00a0` : text, shown })), []);
  useEffect(() => {
    const locate = () => { setPlace(placeFrom(window.location.search)); tell(""); };
    locate(); window.addEventListener("popstate", locate); return () => window.removeEventListener("popstate", locate);
  }, [tell]);
  usePageFocus("id" in place ? `${place.page}:${place.id}` : place.page);
  usePageTitle(content, say(locale, "My data", "マイデータ"));
  const go = useCallback<Go>((url) => {
    window.history.pushState(null, "", url); setPlace(placeFrom(new URL(url, window.location.href).search)); tell("");
    requestAnimationFrame(() => document.getElementById("main-content")?.scrollTo({ top: 0 }));
  }, [tell]);
  const lost = useCallback((reason: Failure) => { if (reason === "access") onAccessLost?.(); }, [onAccessLost]);
  const props = { locale, client, go, lost, tell, onAsk };
  return <div className="my-data" ref={content}>
    <p role="status" className={news.shown && news.text ? "md-notice" : "md-sr"}>{news.text}</p>
    {place.page === "list" ? <List {...props} /> : place.page === "add" ? <Add {...props} /> : <One key={place.id} id={place.id} {...props} />}
  </div>;
}

function Link({ go, url, className, children }: { go: Go; url: string; className?: string; children: ReactNode }) {
  return <a href={url} className={className} onClick={(event) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault(); go(url);
  }}>{children}</a>;
}
const BackLink = ({ go, locale }: { go: Go; locale: Locale }) => <Link go={go} url={listUrl()} className="text-button md-back"><ArrowLeft size={15} aria-hidden="true" />{say(locale, "My data", "マイデータ")}</Link>;
const Loading = ({ locale }: { locale: Locale }) => <p className="md-muted" role="status">{say(locale, "Loading…", "読み込み中…")}</p>;
function Failed({ reason, locale, retry }: { reason: Failure; locale: Locale; retry?: () => void }) {
  return <div className="md-notice is-error" role="alert"><p>{failureText(reason, locale)}</p>
    {retry && <button type="button" className="button secondary" onClick={retry}><RotateCcw size={14} aria-hidden="true" />{say(locale, "Try again", "再試行")}</button>}</div>;
}
function Status({ status, locale }: { status: DatasetRow["status"]; locale: Locale }) {
  return <span className={`md-status is-${status}`}>{status === "draft" ? say(locale, "Draft", "下書き") : status === "ready" ? say(locale, "Ready", "準備完了") : say(locale, "Off", "オフ")}</span>;
}
const PrivateNote = ({ locale }: { locale: Locale }) => <p className="md-private"><LockKeyhole size={14} aria-hidden="true" />{say(locale,
  "Only you can see your data in OCEAN; administrators see only how much you store. It is never mixed into OCEAN's own data. The people who run the database could technically read it.",
  "OCEAN上であなたのデータを見られるのはあなただけです。管理者に表示されるのは件数と容量だけです。OCEANのデータに混ざることはありません。データベースの管理者は技術的には読み取ることができます。")}</p>;

// ---- The list ----

function List({ locale, client, go, lost }: Props) {
  const [state, setState] = useState<Listing | Failure | null>(null);
  const load = useCallback(async () => {
    setState(null);
    const result = await client.list();
    if (!result.ok) lost(result.reason);
    setState(result.ok ? result.value : result.reason);
  }, [client, lost]);
  useEffect(() => { void load(); }, [load]);
  const full = state !== null && typeof state === "object" && state.usage.datasets >= state.limits.datasets;
  return <>
    <header className="md-heading"><div><h1>{say(locale, "My data", "マイデータ")}</h1></div>
      {!full && <Link go={go} url={addUrl()} className="button primary"><Plus size={15} aria-hidden="true" />{say(locale, "Add data", "データを追加")}</Link>}</header>
    {state === null ? <Loading locale={locale} /> : typeof state === "string" ? <Failed reason={state} locale={locale} retry={() => void load()} /> : <>
      {full && <p className="md-notice">{failureText("too_many_datasets", locale)}</p>}
      {!state.datasets.length ? <section className="md-panel md-empty"><h2>{say(locale, "No data yet", "まだデータがありません")}</h2>
        <p>{say(locale, "eDNA needs two files, samples and detections. CTD profiles and temperature loggers need one. Templates show the layout.",
          "環境DNAには試料と検出結果の2つのファイル、CTDと水温ロガーには1つのファイルが必要です。形式はテンプレートで確認できます。")}</p></section>
      : <ul className="md-list">{state.datasets.map(row => <li key={row.id}><Link go={go} url={datasetUrl(row.id)} className="md-row">
        <span className="md-row-name"><strong>{row.name}</strong><Status status={row.status} locale={locale} /></span>
        <span className="md-row-facts">{facts(row, locale)}</span></Link></li>)}</ul>}
      <Usage state={state} locale={locale} />
    </>}
    <PrivateNote locale={locale} />
  </>;
}
/** Said only when it matters: space is running out, or a draft would be deleted. */
export function Usage({ state: { usage, limits, datasets }, locale }: { state: Listing; locale: Locale }) {
  const near = usage.datasets >= limits.datasets * 0.8 || usage.bytes >= limits.bytes * 0.8;
  const parts = [near && say(locale, `${usage.datasets} of ${limits.datasets} datasets, ${fileSize(usage.bytes)} of ${fileSize(limits.bytes)} used.`, `データセット ${usage.datasets} / ${limits.datasets}、容量 ${fileSize(usage.bytes)} / ${fileSize(limits.bytes)}。`),
    datasets.some(row => row.status === "draft") && say(locale, `Drafts are deleted after ${limits.draft_days} days without changes.`, `下書きは${limits.draft_days}日間変更がないと削除されます。`)].filter(Boolean);
  return parts.length ? <p className="md-muted">{parts.join(locale === "en" ? " " : "")}</p> : null;
}
function facts(row: DatasetRow, locale: Locale): string {
  const s = row.summary;
  const parts = [s.casts ? say(locale, `${count(s.casts)} CTD ${s.casts === 1 ? "cast" : "casts"}`, `CTD観測 ${count(s.casts)} 回`) : "", s.stations ? say(locale, `${count(s.stations)} ${s.stations === 1 ? "station" : "stations"}`, `${count(s.stations)} 観測点`) : "", s.samples ? say(locale, `${count(s.samples)} samples`, `${count(s.samples)} 試料`) : "", s.loggers ? say(locale, `${count(s.loggers)} temperature ${s.loggers === 1 ? "logger" : "loggers"}`, `水温ロガー ${count(s.loggers)} 台`) : "", s.sites ? say(locale, `${count(s.sites)} ${s.sites === 1 ? "site" : "sites"}`, `${count(s.sites)} 地点`) : "",
    s.taxa ? say(locale, `${count(s.taxa)} species or groups`, `${count(s.taxa)} 分類群`) : "", s.first ? `${day(s.first, locale)} – ${day(s.last, locale)}` : ""].filter(Boolean);
  return parts.join(" · ") || say(locale, `Last changed ${day(row.updated, locale)}`, `最終更新 ${day(row.updated, locale)}`);
}

// ---- Adding: name it, then files, check and details on the dataset's own page ----

function Add({ locale, client, go, lost }: Props) {
  const [name, setName] = useState(""), [kind, setKind] = useState<Kind>("edna"), [busy, setBusy] = useState(false), [failure, setFailure] = useState<Failure | null>(null);
  const start = async () => {
    if (!name.trim() || busy) return;
    setBusy(true); setFailure(null);
    const result = await client.create(name.trim(), kind);
    if (result.ok) { window.history.replaceState(null, "", listUrl()); go(datasetUrl(result.value.id)); return; }
    lost(result.reason); setFailure(result.reason); setBusy(false);
  };
  return <>
    <BackLink go={go} locale={locale} />
    <header className="md-heading"><div><h1>{say(locale, "Add data", "データを追加")}</h1></div></header>
    <form className="md-panel" onSubmit={(event) => { event.preventDefault(); void start(); }}>
      <fieldset className="md-kinds"><legend>{say(locale, "What kind of data is it?", "データの種類")}</legend>
        {(["edna", "ctd", "logger"] as const).map(k => <label key={k}><input type="radio" name="kind" checked={kind === k} onChange={() => setKind(k)} /><span><strong>{kindName(k, locale)}</strong>
          <small>{k === "edna" ? say(locale, "Two files: samples and detections", "ファイル2つ：試料と検出結果") : k === "logger" ? say(locale, "One file, one row per reading", "ファイル1つ：記録ごとに1行") : say(locale, "One file, one row per depth", "ファイル1つ：水深ごとに1行")}</small></span></label>)}</fieldset>
      <label className="md-field"><span>{say(locale, "Name", "名前")}</span>
        <input value={name} maxLength={120} onChange={(event) => setName(event.target.value)} placeholder={say(locale, "For example: Matsushima survey 2024", "例：松島湾調査 2024")} /></label>
      {failure && <Failed reason={failure} locale={locale} />}
      <button type="submit" className="button primary" {...off(!name.trim() || busy)}>{busy ? say(locale, "Creating…", "作成中…") : say(locale, "Continue", "次へ")}</button>
    </form>
    <PrivateNote locale={locale} />
  </>;
}

// ---- One dataset: a draft being completed, or a saved one being managed ----

const EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
function save(filename: string, parts: BlobPart[]) {
  const url = URL.createObjectURL(new Blob(parts, { type: /\.xlsx$/i.test(filename) ? EXCEL : "text/csv;charset=utf-8" })), anchor = document.createElement("a");
  anchor.href = url; anchor.download = filename; anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
const readBase64 = (file: File) => new Promise<string>((resolve, reject) => {
  const reader = new FileReader();
  reader.onload = () => resolve(String(reader.result).split(",", 2)[1] ?? ""); reader.onerror = () => reject(reader.error);
  reader.readAsDataURL(file);
});

function One({ id, locale, client, go, lost, tell, onAsk }: Props & { id: string }) {
  const [data, setData] = useState<Dataset | null>(null), [failure, setFailure] = useState<Failure | null>(null);
  const [busy, setBusy] = useState<string | null>(null), [error, setError] = useState<{ at: string; reason: Failure } | null>(null);
  const [confirming, setConfirming] = useState(false), [name, setName] = useState<string | null>(null);
  const [folder, setFolder] = useState<Folder | null>(null); // what the ANEMONE folder just chosen held
  const refocus = useRefocus(), unsaved = useRef<Partial<Details> | null>(null); // details typed but not saved yet; saving the dataset keeps them too
  const load = useCallback(async () => {
    setFailure(null);
    const result = await client.get(id);
    if (result.ok) setData(result.value); else { lost(result.reason); setFailure(result.reason); }
  }, [client, id, lost]);
  useEffect(() => { void load(); }, [load]);
  /** Run one change at a time; `at` says which part of the page shows a failure. `focus`: where to go on if the control used is no longer there. */
  const run = async (at: string, work: () => ReturnType<MyDataClient["get"]>, done?: { focus?: string; news?: (data: Dataset) => string }) => {
    if (busy) return false;
    setBusy(at); setError(null); tell("");
    const result = await work();
    setBusy(null);
    if (result.ok) { if (done?.focus) refocus(done.focus); setData(result.value); if (done?.news) tell(done.news(result.value)); return true; }
    lost(result.reason); setError({ at, reason: result.reason }); return false;
  };
  const checked = (now: Dataset) => checkNews((now.replacement ?? now).report, locale);
  const choose = (role: Role) => async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]; event.target.value = "";
    if (!file) return;
    if (file.size > MAX_FILE) { setError({ at: role, reason: "too_large" }); return; }
    if (!file.size) { setError({ at: role, reason: "empty_file" }); return; }
    setFolder(null);
    await run(role, async () => {
      let content: string;
      try { content = await readBase64(file); } catch { return { ok: false, reason: "unavailable" }; }
      return client.upload(id, role, file.name, content, data?.status !== "draft");
    }, { focus: "md-new", news: checked });
  };
  const chooseFolder = async (event: ChangeEvent<HTMLInputElement>) => {
    const files = [...event.target.files ?? []]; event.target.value = "";
    if (!files.length) return;
    setFolder(null);
    await run("folder", async () => {
      const bundle = await anemoneBundle(files, readBase64);
      if (!bundle.ok) return bundle;
      const result = await client.folder(id, bundle.value, data?.status !== "draft");
      if (!result.ok) return result;
      setFolder(result.value.folder);
      return { ok: true, value: result.value.dataset };
    }, { focus: "md-new", news: checked });
  };
  const download = async (role: Role) => {
    if (busy) return;
    setBusy("download-" + role); setError(null);
    const result = await client.download(id, role);
    setBusy(null);
    if (!result.ok) { lost(result.reason); setError({ at: role, reason: result.reason }); return; }
    save(result.value.filename, [Uint8Array.from(atob(result.value.content), c => c.charCodeAt(0))]);
  };
  const remove = async () => {
    if (busy) return;
    setBusy("delete"); setError(null);
    const result = await client.remove(id);
    if (result.ok) { window.history.replaceState(null, "", listUrl()); go(listUrl()); tell(say(locale, "Dataset deleted.", "データセットを削除しました。"), true); return; }
    setBusy(null); lost(result.reason); setError({ at: "delete", reason: result.reason });
  };
  if (!data) return <><BackLink go={go} locale={locale} />{failure ? <Failed reason={failure} locale={locale} retry={failure === "missing" ? undefined : () => void load()} /> : <Loading locale={locale} />}</>;
  const roles = ROLES[data.kind], ctd = data.kind === "ctd", logger = data.kind === "logger", edna = data.kind === "edna";
  const draft = data.status === "draft", failed = (at: string) => error?.at === at && <Failed reason={error.reason} locale={locale} />;
  const errors = data.report.problems.filter(p => p.level === "error"), complete = roles.every(role => data.files.some(f => f.role === role));
  const columns = (choices: ColumnChoices) => void run("columns", () => client.update(id, { columns: choices }), { focus: "md-check", news: checked });
  const state = ({ status }: Dataset) => say(locale, status === "off" ? "Off: not used on any page." : ctd ? "In use." : logger ? "In use. The pages of your own eDNA sites at the same place show its temperatures." : "In use. To see it on a species page, switch on “Also show my data” there.",
    status === "off" ? "オフ：どのページでも使用されません。" : ctd ? "使用中です。" : logger ? "使用中です。同じ場所にある自分の環境DNAの地点のページに、水温が表示されます。" : "使用中です。種のページに表示するには、そのページで「自分のデータも表示」をオンにしてください。");
  return <>
    <BackLink go={go} locale={locale} />
    <header className="md-heading"><div>
      {name === null ? <h1>{data.name}</h1> : <form className="md-rename" onSubmit={(event) => { event.preventDefault(); if (name.trim()) void run("name", () => client.update(id, { name: name.trim() })).then(ok => { if (ok) { refocus("md-rename"); setName(null); } }); }}>
        <input aria-label={say(locale, "Name", "名前")} value={name} maxLength={120} autoFocus onChange={(event) => setName(event.target.value)} />
        <button type="submit" className="button primary" {...off(!name.trim() || !!busy)}>{say(locale, "Save", "保存")}</button>
        <button type="button" className="text-button" onClick={() => { refocus("md-rename"); setName(null); }}>{say(locale, "Cancel", "キャンセル")}</button></form>}
      <p><Status status={data.status} locale={locale} /> {kindName(data.kind, locale)}</p></div>
      {name === null && <button type="button" id="md-rename" className="text-button" onClick={() => setName(data.name)}>{say(locale, "Rename", "名前を変更")}</button>}</header>
    {failed("name")}
    <section className="md-panel" aria-labelledby="md-files"><h2 id="md-files" tabIndex={-1}>{say(locale, "Files", "ファイル")}</h2>
      {draft && ctd && <p className="md-muted">{say(locale, "Excel (.xlsx), CSV or tab-separated text, up to 10 MB, one row per depth. Use the template or your own table. Each cast needs a cast_id, a station, a date and depths.",
        "Excel（.xlsx）、CSVまたはタブ区切りテキスト、10 MBまで。水深ごとに1行です。テンプレートのほか、お手持ちの表も使えます。観測ごとにcast_id、観測点、日付、水深が必要です。")}</p>}
      {draft && logger && <p className="md-muted">{say(locale, "Excel (.xlsx), CSV or tab-separated text, up to 10 MB and 300,000 rows. Use the template or your own table, such as a CSV exported from HOBOware. Each row needs a time and a temperature. If no column holds the site, you can type its name.",
        "Excel（.xlsx）、CSVまたはタブ区切りテキスト、10 MB・30万行まで。テンプレートのほか、HOBOwareから書き出したCSVなど、お手持ちの表も使えます。各行に日時と水温が必要です。地点の列がない場合は、地点名を入力できます。")}</p>}
      {draft && edna && <p className="md-muted">{say(locale, "Excel (.xlsx), CSV or tab-separated text, up to 10 MB each. Use the templates or your own tables. If both are in one Excel file, choose that file for each. List every water sample, including those where nothing was detected.",
        "Excel（.xlsx）、CSVまたはタブ区切りテキスト、各10 MBまで。テンプレートのほか、お手持ちの表も使えます。両方の表が1つのExcelファイルにある場合は、それぞれに同じファイルを選んでください。検出がなかった試料も含め、すべての試料を記載してください。")}</p>}
      {roles.map(role => { const file = data.files.find(f => f.role === role);
        return <div key={role} className="md-file"><div><strong>{roleName(role, locale)}</strong>
          <small>{file ? `${file.filename} · ${fileSize(file.bytes)}` : role === "samples" ? say(locale, "One row per water sample", "試料ごとに1行") : role === "profiles" ? say(locale, "One row per depth", "水深ごとに1行") : role === "temperatures" ? say(locale, "One row per reading", "記録ごとに1行") : say(locale, "Species and read counts for each sample", "試料ごとの種とリード数")}</small></div>
          <div className="md-actions">
            {draft && <button type="button" className="text-button" onClick={() => save(`ocean-${data.kind}-${role}-template.csv`, ["\ufeff", TEMPLATES[role]])}><Download size={14} aria-hidden="true" />{say(locale, "Template", "テンプレート")}<span className="md-sr"> {roleName(role, locale)}</span></button>}
            {file && <button type="button" className="text-button" {...off(!!busy)} onClick={() => void download(role)}><Download size={14} aria-hidden="true" />{say(locale, "Download", "ダウンロード")}<span className="md-sr"> {roleName(role, locale)}</span></button>}
            {(draft || !data.replacement) && <FileButton label={busy === role ? say(locale, "Checking…", "確認中…") : file ? say(locale, "Replace file", "差し替え") : say(locale, "Choose file", "ファイルを選択")} hint={roleName(role, locale)} disabled={!!busy} onChange={choose(role)} />}
          </div>{failed(role)}<AlsoIn others={data.also_in} role={role} locale={locale} go={go} /></div>; })}
      {edna && (draft || !data.replacement) && <FolderRow locale={locale} working={busy === "folder"} disabled={!!busy} replaces={data.files.length > 0} onChange={(event) => void chooseFolder(event)}>{failed("folder")}</FolderRow>}
      {folder && !data.replacement && <p className="md-muted" role="status">{folderText(folder, locale)}</p>}
    </section>
    {data.replacement && <NewFiles data={data} waiting={data.replacement} locale={locale} busy={busy} failed={failed} choose={choose} note={folder && folderText(folder, locale)} onZone={(zone) => void run("replace", () => client.replace(id, "check", zone), { news: checked })} onUnit={(name, unit) => void run("replace", () => client.replace(id, "check", undefined, { [name]: unit }), { news: checked })}
      onColumns={(columns) => void run("replace", () => client.replace(id, "check", undefined, undefined, undefined, columns), { focus: "md-new", news: checked })}
      onUse={() => { setFolder(null); void run("replace", () => client.replace(id, "use", undefined, undefined, data.replacement!.token), { focus: "md-files", news: () => say(locale, "The new files are in use.", "新しいファイルを使用しています。") }); }} onCancel={() => { setFolder(null); void run("replace", () => client.replace(id, "cancel"), { focus: "md-files", news: () => say(locale, "New files discarded.", "新しいファイルを破棄しました。") }); }} />}
    {data.files.length > 0 && <section className="md-panel" aria-labelledby="md-check"><h2 id="md-check" tabIndex={-1}>{data.replacement ? say(locale, "Check of the current files", "現在のファイルの確認結果") : say(locale, "Check", "確認結果")}</h2><Check report={data.report} zone={draft ? "md-zone" : data.replacement ? "md-new-zone" : undefined} locale={locale} />
      {edna && data.details.time_zone === "Asia/Tokyo" && !!data.report.summary.first && <p className="md-muted">{utcDays(locale)}</p>}
      {draft && <SheetChoice report={data.report} locale={locale} busy={!!busy} onColumns={columns} />}
      {draft && <SiteName report={data.report} locale={locale} busy={!!busy} onColumns={columns} />}
      {draft && <DateOrder report={data.report} locale={locale} busy={!!busy} onColumns={columns} />}
      {draft && <MadeColumn report={data.report} locale={locale} busy={!!busy} onColumns={columns} />}
      {draft && <ColumnTable report={data.report} chosen={data.columns_chosen} locale={locale} busy={!!busy} onColumns={columns} />}{failed("columns")}
      <UnitTable rows={data.report.summary.measurements} locale={locale} busy={!!busy} onUnit={draft ? (name, unit) => void run("units", () => client.update(id, { units: { [name]: unit } }), { news: checked }) : undefined} />{failed("units")}<SiteMap kind={data.kind} sites={data.sites} locale={locale} /></section>}
    {!!data.report.summary.taxa && <Names rows={data.names} total={data.report.summary.taxa} locale={locale} busy={!!busy} failure={failed("names")} onAnswer={(names) => void run("names", () => client.update(id, { names }), { focus: "md-names", news: (now) => namesNews(now.names?.filter(row => row.status === "ask").length ?? 0, locale) })} />}
    <DetailsForm key={data.id} data={data} locale={locale} busy={!!busy} saving={busy === "details"} failure={failed("details")} unsaved={unsaved} onSave={(details) => run("details", () => client.update(id, { details: details as Details }), { news: (now) => "time_zone" in details && now.files.length ? checked(now) : say(locale, "Details saved.", "詳細を保存しました。") })} />
    {draft && <section className="md-panel md-finish">
      <p className="md-muted">{!complete ? !edna ? say(locale, "Add the file to finish.", "ファイルを追加すると完了できます。") : say(locale, "Add both files to finish.", "両方のファイルを追加すると完了できます。") : errors.length ? say(locale, "Fix the problems above to finish.", "上の問題を修正すると完了できます。")
        : ctd ? say(locale, "The file is ready to save. By saving, you confirm the units above.", "ファイルを保存できます。保存すると、上の単位を確認したことになります。") : logger ? say(locale, "The file is ready to save.", "ファイルを保存できます。") : say(locale, "The files are ready to save.", "ファイルを保存できます。")}</p>
      <button type="button" className="button primary" disabled={!data.report.ok} {...off(!!busy)} onClick={() => void run("status", () => client.update(id, { status: "ready", ...(data.token ? { token: data.token } : {}), ...(unsaved.current ? { details: unsaved.current as Details } : {}) }), { focus: "md-state", news: () => say(locale, "Dataset saved.", "データセットを保存しました。") })}>{say(locale, "Save dataset", "データセットを保存")}</button></section>}
    {!draft && <section className="md-panel md-finish"><p id="md-state" tabIndex={-1} className="md-muted">{state(data)}</p>
      <button type="button" className="button secondary" {...off(!!busy)} onClick={() => void run("status", () => client.update(id, { status: data.status === "off" ? "ready" : "off" }), { news: state })}>{data.status === "off" ? say(locale, "Turn on", "オンにする") : say(locale, "Turn off", "オフにする")}</button></section>}
    {failed("status")}
    {data.status === "ready" && ctd && <CastPanel key={`casts-${data.id}:${data.version}`} id={data.id} locale={locale} client={client} lost={lost} />}
    {data.status === "ready" && logger && <LoggerPanel key={`loggers-${data.id}:${data.version}`} id={data.id} locale={locale} client={client} lost={lost} />}
    {data.status === "ready" && onAsk && <ChatUse data={data} locale={locale} busy={!!busy} failure={failed("chat")} onChange={(chat) => void run("chat", () => client.update(id, { chat }), { focus: "md-chat", news: (now) => chatState(!!now.chat, locale) })} onAsk={onAsk} />}
    {data.status === "ready" && edna && !!data.report.summary.with_coordinates && <SatelliteUse key={`satellite-${data.id}:${data.version}`} data={data} locale={locale} client={client} lost={lost} onChange={(satellite) => setData(now => now && { ...now, satellite })} />}
    {data.status === "ready" && edna && !!data.sites?.length && <Sites data={data} locale={locale} />}
    <section className="md-delete">{confirming ? <div className="md-notice is-error" role="alertdialog" aria-label={say(locale, "Delete this dataset?", "このデータセットを削除しますか？")}>
      <p>{say(locale, "Delete this dataset and its files? This can't be undone. Copies may remain in database backups until those expire.", "このデータセットとファイルを削除しますか？元に戻せません。データベースのバックアップには、期限が切れるまでコピーが残る場合があります。")}</p>
      <div className="md-actions"><button type="button" className="button md-remove" {...off(!!busy)} onClick={() => void remove()}>{say(locale, "Delete", "削除")}</button>
        <button type="button" className="text-button" autoFocus onClick={() => { refocus("md-delete"); setConfirming(false); }}>{say(locale, "Keep it", "残す")}</button></div></div>
      : <button type="button" id="md-delete" className="text-button md-danger" {...off(!!busy)} onClick={() => { if (!busy) setConfirming(true); }}><Trash2 size={14} aria-hidden="true" />{say(locale, "Delete dataset", "データセットを削除")}</button>}{failed("delete")}</section>
    <PrivateNote locale={locale} />
  </>;
}

/** The result of a check in one sentence, for those who can't see the page change. */
export function checkNews(report: Report, locale: Locale): string {
  const problems = shownProblems(report).length, units = report.summary.measurements?.filter(m => m.name !== "ph" && m.unit === null).length ?? 0;
  const parts = [problems ? say(locale, `${problems} ${problems === 1 ? "problem" : "problems"}`, `問題${problems}件`) : report.ok ? say(locale, "no problems found", "問題は見つかりませんでした") : "",
    units ? say(locale, `${units} ${units === 1 ? "unit" : "units"} to choose`, `単位の選択${units}件`) : ""].filter(Boolean);
  return say(locale, `Check finished${parts.length ? `: ${parts.join(", ")}` : ""}.`, `確認が完了しました${parts.length ? `：${parts.join("、")}` : ""}。`);
}
const namesNews = (left: number, locale: Locale) => left ? say(locale, `${count(left)} ${left === 1 ? "name needs" : "names need"} your answer.`, `${count(left)}件の確認が必要です。`) : say(locale, "All names are answered.", "すべての種名を確認しました。");
const chatState = (on: boolean, locale: Locale) => on ? say(locale, "Ask OCEAN can use this dataset.", "「OCEANに質問」でこのデータセットを使用できます。") : say(locale, "Ask OCEAN doesn't use this dataset.", "「OCEANに質問」ではこのデータセットを使用していません。");

/** Whether Ask OCEAN may use this dataset. Off until the person turns it on, knowing what is sent where. */
export function ChatUse({ data, locale, busy, failure, onChange, onAsk }: { data: Dataset; locale: Locale; busy: boolean; failure: ReactNode; onChange: (chat: boolean) => void; onAsk: (question: string) => void }) {
  const ctd = data.kind === "ctd", logger = data.kind === "logger";
  return <section className="md-panel" aria-labelledby="md-chat"><h2 id="md-chat" tabIndex={-1}>{say(locale, "Ask OCEAN", "OCEANに質問")}</h2>
    {data.chat ? <><p>{chatState(true, locale)}</p>
      <div className="md-actions"><button type="button" className="button primary" {...off(busy)} onClick={() => !busy && onAsk(logger ? say(locale, `What water temperatures did the loggers in my dataset “${data.name}” record, month by month?`, `自分のデータセット「${data.name}」の水温ロガーは、月ごとにどのような水温を記録しましたか？`) : ctd ? say(locale, `What do the casts in my dataset “${data.name}” show, and how do they compare with OCEAN's CTD casts?`, `自分のデータセット「${data.name}」のCTD観測から何がわかりますか？OCEANのCTD観測と比べてどうですか？`) : say(locale, `What did my dataset “${data.name}” find, and how does it compare with OCEAN's sites nearby?`, `自分のデータセット「${data.name}」では何が見つかりましたか？近くのOCEANの地点と比べてどうですか？`))}>{say(locale, "Ask about this data", "このデータについて質問")}</button>
        <button type="button" className="button secondary" {...off(busy)} onClick={() => onChange(false)}>{say(locale, "Stop using it in chat", "チャットでの使用をやめる")}</button></div></>
      : <><p>{chatState(false, locale)}</p>
        <button type="button" className="button secondary" {...off(busy)} onClick={() => onChange(true)}>{say(locale, "Allow in Ask OCEAN", "「OCEANに質問」での使用を許可")}</button></>}
    <p className="md-muted">{logger ? say(locale,
      "To answer, OCEAN sends Google's AI model the parts of this dataset the question needs: its name, your sites and logger names, dates, coordinates, depths, daily or monthly temperatures with the number of readings, and the method you described. Of the temperatures, only daily or monthly values are sent: mean, lowest and highest. With one reading a day, these are your readings. “Measured by” and your notes aren't sent. If you stop, answers already in your chats stay there, and continuing one of those chats sends its earlier messages again.",
      "回答のため、質問に必要な部分がGoogleのAIモデルに送信されます。対象は、データセット名、地点名、ロガーの名前、日付、座標、水深、日ごとまたは月ごとの水温と記録数、記入した方法です。水温は日ごとまたは月ごとの値（平均・最低・最高）のみが送信されますが、記録が1日1回の場合は、記録そのものと同じ値になります。「観測者・機関」とメモは送信されません。使用をやめても、チャットに保存済みの回答は残り、そのチャットを続けると以前のメッセージが再び送信されます。") : ctd ? say(locale,
      "To answer, OCEAN sends Google's AI model the parts of this dataset the question needs: its name, your stations and cast names, dates, coordinates, depths, measurements with their units, and the method you described. “Measured by” and your notes aren't sent. If you stop, answers already in your chats stay there, and continuing one of those chats sends its earlier messages again.",
      "回答のため、質問に必要な部分がGoogleのAIモデルに送信されます。対象は、データセット名、観測点名、観測（キャスト）の名前、日付、座標、水深、測定値とその単位、記入した方法です。「観測者・機関」とメモは送信されません。使用をやめても、チャットに保存済みの回答は残り、そのチャットを続けると以前のメッセージが再び送信されます。") : say(locale,
      "To answer, OCEAN sends Google's AI model the parts of this dataset the question needs: its name, your sites, sample names, dates, coordinates, water measurements, satellite temperatures you looked up, species and read counts, and the method you described. “Collected by” and your notes aren't sent. If you stop, answers already in your chats stay there, and continuing one of those chats sends its earlier messages again.",
      "回答のため、質問に必要な部分がGoogleのAIモデルに送信されます。対象は、データセット名、地点、試料名、日付、座標、水質の測定値、取得した衛星海面水温、種名、リード数、記入した分析方法です。「採取者・機関」とメモは送信されません。使用をやめても、チャットに保存済みの回答は残り、そのチャットを続けると以前のメッセージが再び送信されます。")}</p>
    {failure}
  </section>;
}

/** Satellite temperature for the samples. Nothing is sent until the person asks; the page then asks for one batch after another. */
export function SatelliteUse({ data, locale, client, lost, onChange }: { data: Dataset; locale: Locale; client: MyDataClient; lost: (reason: Failure) => void; onChange: (satellite: Satellite | null) => void }) {
  const [running, setRunning] = useState(false), [failure, setFailure] = useState<Failure | null>(null);
  const s = data.satellite, left = s ? s.total - s.done : 0, used = s ? s.source ?? "mur" : null;
  const [chosen, setChosen] = useState<string | null>(null);
  const source = chosen ?? used ?? "mur", other = used !== null && source !== used;
  const refocus = useRefocus(), again = () => refocus("md-satellite");
  const turn = useRef(0); // a new turn ends the one before it, and so does leaving the page
  useEffect(() => () => { turn.current += 1; }, []);
  const ask = async (on: boolean) => {
    if (on && running) return;
    const mine = ++turn.current;
    again(); setRunning(true); setFailure(null);
    for (;;) {
      const result = await client.satellite(data.id, on, data.version, on ? source : undefined);
      if (mine !== turn.current) return;
      if (!result.ok) { lost(result.reason); setFailure(result.reason); break; }
      if (result.value.version !== data.version) { setFailure("files_replaced"); break; }
      const now = result.value.satellite ?? null;
      again(); onChange(now);
      if (!now) setChosen(null);
      if (!now || now.done >= now.total || (now.source ?? "mur") !== source) break;
    }
    setRunning(false);
  };
  return <section className="md-panel" aria-labelledby="md-satellite"><h2 id="md-satellite" tabIndex={-1}>{say(locale, "Satellite temperature", "衛星海面水温")}</h2>
    {s && <p role="status">{other && running ? say(locale, `Looking up in ${satelliteSource(source).name}…`, `${satelliteSource(source).name}から取得中…`) : running && left > 0 ? say(locale, `Looking up: ${count(s.done)} of ${count(s.total)} samples done. You can leave this page and continue later.`, `取得中：${count(s.total)} 試料中 ${count(s.done)} 件が完了。このページを離れても、後で続きから再開できます。`)
        : left > 0 ? say(locale, `Paused: ${count(s.done)} of ${count(s.total)} samples done.`, `一時停止中：${count(s.total)} 試料中 ${count(s.done)} 件が完了。`)
        : say(locale, `Found for ${count(s.found)} of ${count(s.total)} samples with coordinates, from ${satelliteSource(used).name}.`, `座標のある ${count(s.total)} 試料のうち ${count(s.found)} 件で見つかりました（${satelliteSource(used).name}）。`)}
        {left === 0 && s.later > 0 && " " + say(locale, `${count(s.later)} ${s.later === 1 ? "is" : "are"} too recent: try again later.`, `${count(s.later)} 件は日付が新しすぎます。後日もう一度お試しください。`)}
        {left === 0 && s.total - s.found - s.later > 0 && " " + say(locale, `The others have no satellite value: no sea within about ${satelliteSource(used).reach} km, or no data for that day.`, `ほかの試料には衛星の値がありません（約${satelliteSource(used).reach} km以内に海がない、またはその日のデータがない場合）。`)}</p>}
    <label className="md-field"><span>{say(locale, "Source", "データ元")}</span>
      <select value={source} {...off(running)} onChange={(event) => { if (running) return; setChosen(event.target.value); setFailure(null); }}>
        {Object.entries(SATELLITE_SOURCES).map(([id, one]) => <option key={id} value={id}>{one.name} ({say(locale, ...one.about)})</option>)}</select></label>
    {other && !running && !!s?.done && <p className="md-muted">{say(locale, `Temperatures from ${satelliteSource(source).name} will replace those from ${satelliteSource(used).name}. The two aren't mixed, as they can differ near the coast.`, `${satelliteSource(source).name}の水温が${satelliteSource(used).name}の水温に置き換わります。沿岸では値が異なることがあるため、両方を混ぜて使うことはありません。`)}</p>}
    <div className="md-actions">
      {!s ? <button type="button" className="button secondary" {...off(running)} onClick={() => void ask(true)}>{running ? say(locale, "Looking up…", "取得中…") : say(locale, "Look up satellite temperature", "衛星海面水温を取得")}</button>
        : <>{!running && other && <button type="button" className="button secondary" onClick={() => void ask(true)}>{say(locale, "Use this source", "このデータ元を使用")}</button>}
          {!running && !other && (left > 0 || s.later > 0) && <button type="button" className="button secondary" onClick={() => void ask(true)}>{left > 0 ? say(locale, "Continue", "続ける") : say(locale, "Look up again", "もう一度取得")}</button>}
          <button type="button" className="text-button" onClick={() => void ask(false)}>{say(locale, "Remove satellite temperature", "衛星海面水温を削除")}</button></>}</div>
    <p className="md-muted">{say(locale,
      "This sends your sampling places, rounded to about 1 km, and dates to public servers of NOAA or NASA in the United States. Your name, sample names, species and results aren't sent. Removing it here deletes the temperatures from OCEAN, but can't take back what was sent.",
      "採水場所（約1 km単位に丸めたもの）と日付が、米国にあるNOAAまたはNASAの公開サーバーに送信されます。氏名、試料名、種名、検出結果は送信されません。ここで削除するとOCEANから水温が消えますが、送信済みの情報は取り消せません。")}</p>
    {failure && <Failed reason={failure} locale={locale} />}
  </section>;
}

/** The dataset's sites, each a click from the comparison page. */
function Sites({ data, locale }: { data: Dataset; locale: Locale }) {
  return <section className="md-panel" aria-labelledby="md-sites"><h2 id="md-sites">{say(locale, "Your sites", "自分の地点")}</h2>
    <ul className="md-names is-plain">{data.sites!.map(({ key, site, samples }) => <li key={key}><p><Link go={openElsewhere} url={siteUrl(mySiteId(data.id, key!))}>{site}</Link> <small>{say(locale, `${count(samples)} ${samples === 1 ? "sample" : "samples"}`, `${count(samples)} 試料`)}</small></p>
      <Link go={openElsewhere} url={compareUrl("sites", mySiteId(data.id, key!))} className="text-button">{say(locale, "Compare", "比較する")}<span className="md-sr"> {site}</span></Link></li>)}</ul></section>;
}

function FileButton({ label, hint, disabled, onChange }: { label: string; hint: string; disabled: boolean; onChange: (event: ChangeEvent<HTMLInputElement>) => void }) {
  const input = useRef<HTMLInputElement>(null);
  return <><button type="button" className="button secondary" {...off(disabled)} onClick={() => !disabled && input.current?.click()}><FileUp size={14} aria-hidden="true" />{label}<span className="md-sr"> {hint}</span></button>
    <input ref={input} type="file" accept=".xlsx,.csv,.tsv,.txt,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv,text/tab-separated-values,text/plain" hidden aria-hidden="true" tabIndex={-1} onChange={onChange} /></>;
}

/** The same file in another dataset is usually a second upload by mistake. Only pointed out: it can be meant. */
export function AlsoIn({ others, role, locale, go }: { others: Dataset["also_in"]; role: Role; locale: Locale; go: Go }) {
  const same = others?.filter(other => other.role === role) ?? [];
  return same.length ? <p className="md-muted md-also"><TriangleAlert size={14} aria-hidden="true" /> {say(locale, "The same file is also in ", "同じファイルが次のデータセットにもあります：")}
    {same.map((other, i) => <span key={other.id}>{i > 0 && say(locale, ", ", "、")}<Link go={go} url={datasetUrl(other.id)}>{other.name}</Link></span>)}{say(locale, ".", "")}</p> : null;
}

/** The person's datasets in use, for the Context Catalog: a section of its own, never in its counts. */
export function MyDatasets({ mine, locale }: { mine?: MyDataClient; locale: Locale }) {
  const [rows, setRows] = useState<DatasetRow[]>([]);
  useEffect(() => {
    let current = true;
    setRows([]);
    // Without an answer the catalogue is simply as it is for everyone; the My data tab says what went wrong.
    void mine?.list().then(result => { if (current && result.ok) setRows(result.value.datasets); });
    return () => { current = false; };
  }, [mine]);
  return <MyDatasetList rows={rows} locale={locale} />;
}
export function MyDatasetList({ rows, locale }: { rows: DatasetRow[]; locale: Locale }) {
  const used = rows.filter(row => row.status === "ready");
  return used.length ? <section className="ch-family ch-own" aria-labelledby="ch-own"><header><h3 id="ch-own">{say(locale, "My data", "マイデータ")}</h3>
    <span className="ch-family-meta">{say(locale, "Added by you, not reviewed. Only you can see it.", "自分で追加したデータ（未レビュー）。あなただけが見られます。")}</span></header>
    <ul className="ch-datasets">{used.map(row => <li key={row.id}><Link go={openElsewhere} url={datasetUrl(row.id)}><LockKeyhole size={17} aria-hidden="true" />
      <span className="ch-name"><strong>{row.name}</strong><span>{kindName(row.kind, locale)} · {facts(row, locale)}</span></span><ChevronRight size={16} aria-hidden="true" /></Link></li>)}</ul></section> : null;
}

/** Both files at once, from a folder downloaded from the ANEMONE database. */
export function FolderRow({ locale, working, disabled, replaces, onChange, children }: { locale: Locale; working: boolean; disabled: boolean; replaces: boolean; onChange: (event: ChangeEvent<HTMLInputElement>) => void; children?: ReactNode }) {
  const input = useRef<HTMLInputElement>(null);
  return <div className="md-file"><div><strong>{say(locale, "Or an ANEMONE folder", "またはANEMONEのフォルダ")}</strong>
    <small>{say(locale, `Gives both files${replaces ? " and replaces the ones above" : ""}. The sequence files in it aren't sent.`, `両方のファイルを作成します${replaces ? "（上のファイルは差し替えられます）" : ""}。配列ファイルは送信されません。`)}</small></div>
    <div className="md-actions"><button type="button" className="button secondary" {...off(disabled)} onClick={() => !disabled && input.current?.click()}><FolderUp size={14} aria-hidden="true" />{working ? say(locale, "Reading…", "読み取り中…") : say(locale, "Choose folder", "フォルダを選択")}</button>
      <input ref={input} type="file" multiple hidden aria-hidden="true" tabIndex={-1} onChange={onChange} {...{ webkitdirectory: "" }} /></div>{children}</div>;
}

/** New files for a saved dataset: checked beside the ones in use, which stay until the person says so. */
export function NewFiles({ data, waiting, locale, busy, failed, choose, note, onZone, onUnit, onColumns, onUse, onCancel }: { data: Dataset; waiting: Replacement; locale: Locale; busy: string | null; failed: (at: string) => ReactNode;
  choose: (role: Role) => (event: ChangeEvent<HTMLInputElement>) => void; note?: string | null; onZone: (zone: Details["time_zone"]) => void; onUnit?: (name: string, unit: string | null) => void; onColumns?: (columns: ColumnChoices) => void; onUse: () => void; onCancel: () => void }) {
  return <section className="md-panel md-new" aria-labelledby="md-new"><h2 id="md-new" tabIndex={-1}>{say(locale, "New files", "新しいファイル")}</h2>
    <p className="md-muted">{say(locale, "Not in use yet. Your saved files stay in use until you choose “Use the new files”. New files left waiting for 7 days are deleted.", "まだ使用されていません。「新しいファイルを使う」を選ぶまで、保存済みのファイルが使用されます。7日間使用しないと、新しいファイルは削除されます。")}</p>
    {ROLES[data.kind].map(role => { const file = waiting.files.find(f => f.role === role);
      return <div key={role} className="md-file"><div><strong>{roleName(role, locale)}</strong><small>{file ? `${file.filename} · ${fileSize(file.bytes)}` : say(locale, "Stays the same", "変更なし")}</small></div>
        <FileButton label={busy === role ? say(locale, "Checking…", "確認中…") : file ? say(locale, "Choose another", "別のファイルを選択") : say(locale, "Replace this too", "これも差し替え")} hint={roleName(role, locale)} disabled={!!busy} onChange={choose(role)} /></div>; })}
    {note && <p className="md-muted" role="status">{note}</p>}
    <label className="md-field"><span>{zoneLabel(data.kind, locale)}</span>
      <select id="md-new-zone" {...asked(waiting.report)} value={waiting.time_zone ?? ""} {...off(!!busy)} onChange={(event) => onZone((event.target.value || null) as Details["time_zone"])}>
        <option value="">{say(locale, "Not chosen", "未選択")}</option><option value="Asia/Tokyo">{say(locale, "Japan time", "日本時間")}</option><option value="UTC">UTC</option></select></label>
    <div className="md-new-check"><Check report={waiting.report} before={data.report} zone="md-new-zone" locale={locale} />{onColumns && <SheetChoice report={waiting.report} locale={locale} busy={!!busy} onColumns={onColumns} />}{onColumns && <SiteName report={waiting.report} locale={locale} busy={!!busy} onColumns={onColumns} />}{onColumns && <DateOrder report={waiting.report} locale={locale} busy={!!busy} onColumns={onColumns} />}{onColumns && <MadeColumn report={waiting.report} locale={locale} busy={!!busy} onColumns={onColumns} />}{onColumns && <ColumnTable report={waiting.report} chosen={waiting.columns_chosen} locale={locale} busy={!!busy} onColumns={onColumns} />}<UnitTable rows={waiting.report.summary.measurements} locale={locale} busy={!!busy} onUnit={onUnit} /><SiteMap kind={data.kind} sites={waiting.sites} locale={locale} /></div>
    <p className="md-muted">{say(locale, "The files they replace are deleted from OCEAN: download them first if you need them. " + (data.kind !== "edna" ? "Your details and settings stay" : "Your name choices, details and settings stay"), "差し替えた元のファイルはOCEANから削除されます。必要な場合は先にダウンロードしてください。" + (data.kind !== "edna" ? "詳細と設定はそのまま残ります" : "種名の選択、詳細、設定はそのまま残ります"))}
      {data.chat ? say(locale, ", so Ask OCEAN will use the new files", "。「OCEANに質問」では新しいファイルが使用されます") : ""}{say(locale, ".", "。")}
      {data.satellite && say(locale, " Satellite temperatures stay for samples whose place and date are the same.", "衛星海面水温は、場所と日付が同じ試料の分だけ残ります。")}</p>
    <div className="md-actions"><button type="button" className="button primary" disabled={!waiting.report.ok} {...off(!!busy)} onClick={onUse}>{busy === "replace" ? say(locale, "Working…", "処理中…") : say(locale, "Use the new files", "新しいファイルを使う")}</button>
      <button type="button" className="text-button" {...off(!!busy)} onClick={onCancel}>{say(locale, "Discard them", "破棄する")}</button></div>
    {!waiting.report.ok && <p className="md-muted">{say(locale, "Fix the problems above, or discard the new files.", "上の問題を修正するか、新しいファイルを破棄してください。")}</p>}
    {failed("replace")}
  </section>;
}

const ALL_ROLES = [...ROLES.edna, ...ROLES.ctd, ...ROLES.logger];
const zoneLabel = (kind: Kind, locale: Locale) => kind === "ctd" ? say(locale, "Time zone of the cast times", "観測時刻のタイムゾーン") : kind === "logger" ? say(locale, "Time zone of the recorded times", "記録時刻のタイムゾーン") : say(locale, "Time zone of the collection times", "採水時刻のタイムゾーン");
/** Marks the time zone's list while the check waits for it. */
const asked = (report: Report) => report.problems.some(p => p.code === "needs_time_zone") ? { className: "is-open", "aria-invalid": true } : {};
/** Notes that change what the numbers mean: shown with the problems, never only inside the closed list. */
const OPEN_NOTES = ["dates_read_as", "converted_fahrenheit", "zone_from_name", "depths_joined", "zone_in_times"];
const shownProblems = (report: Report) => report.problems.filter(p => p.code !== "missing_file" && p.code !== "needs_unit" && p.level !== "note");
/** What the check understood and what needs fixing. `zone`: the id of the list where the time zone is chosen; a saved dataset without new files has none. */
export function Check({ report, before, zone, locale }: { report: Report; before?: Report; zone?: string; locale: Locale }) {
  const problems = shownProblems(report), open = report.problems.filter(p => OPEN_NOTES.includes(p.code)), notes = report.problems.filter(p => p.level === "note" && !OPEN_NOTES.includes(p.code));
  const shown = counts(report, locale), was = new Map(before ? counts(before, locale) : []);
  return <>
    {shown.length > 0 && <dl className="md-facts">{shown.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}{was.has(label) && was.get(label) !== value && <small className="md-was">{say(locale, `Saved files: ${was.get(label)}`, `保存済み：${was.get(label)}`)}</small>}</dd></div>)}</dl>}
    {report.summary.zone && report.ok && <p className="md-muted">{say(locale, `Days are counted in ${report.summary.zone}.`, `日付は${report.summary.zone}で数えます。`)}</p>}
    {problems.length > 0 && <ul className="md-problems">{problems.map((p, i) => <li key={i} className={`is-${p.level}`}>
      {p.level === "error" ? <CircleAlert size={16} aria-hidden="true" /> : <TriangleAlert size={16} aria-hidden="true" />}
      <div><p><strong>{roleName(p.file, locale)}</strong> {zone && p.code === "needs_time_zone" ? <button type="button" className="md-link" onClick={() => document.getElementById(zone)?.focus()}>{problemText(p, locale)}</button> : p.code === "needs_time_zone" ? say(locale, "The times need a time zone, which can't be set on a saved dataset. Under “Files”, choose “Replace file” and add the same file again. Then choose the time zone and “Use the new files”.",
        "時刻のタイムゾーンが必要ですが、保存済みのデータセットでは設定できません。「ファイル」の「差し替え」で同じファイルを追加し、タイムゾーンを選んでから「新しいファイルを使う」を選んでください。") : problemText(p, locale)}</p>{p.code !== "needs_time_zone" && p.examples.length > 0 && <small>{examplesText(p, locale)}</small>}</div></li>)}</ul>}
    {!problems.length && report.ok && <p className="md-good"><CircleCheck size={16} aria-hidden="true" />{say(locale, "No problems found.", "問題は見つかりませんでした。")}</p>}
    {open.length > 0 && <ul className="md-problems md-open-notes">{open.map((p, i) => <li key={i} className="is-note"><Info size={16} aria-hidden="true" />
      <div><p>{problemText(p, locale)}</p>{p.examples.length > 0 && <small>{examplesText(p, locale)}</small>}</div></li>)}</ul>}
    {notes.length > 0 && <details className="md-read"><summary>{say(locale, "How your files were read", "ファイルの読み取り方")}</summary>
      {ALL_ROLES.map(role => { const own = notes.filter(p => p.file === role), columns = own.filter(p => p.code === "read_as"), rest = own.filter(p => p.code !== "read_as");
        return own.length > 0 && <div key={role}><h3>{roleName(role, locale)}</h3>
          {rest.length > 0 && <ul>{rest.map((p, i) => <li key={i}>{problemText(p, locale)}{p.examples.length > 0 && <small>{examplesText(p, locale)}</small>}</li>)}</ul>}
          {columns.length > 0 && <table><thead><tr><th scope="col">{say(locale, "Your column", "元の列名")}</th><th scope="col">{say(locale, "Read as", "読み取り先")}</th></tr></thead>
            <tbody>{columns.map((p, i) => <tr key={i}><td>{p.column === "–" ? say(locale, "First column (no name)", "最初の列（名前なし）") : p.column}</td><td>{measurementName(p.to ?? "", locale)}</td></tr>)}</tbody></table>}</div>; })}</details>}
  </>;
}
/** The unit of every measured column: as its name states, or as the person chooses. Without `onUnit` they are only shown. */
export function UnitTable({ rows, locale, busy, onUnit }: { rows?: Measurement[]; locale: Locale; busy: boolean; onUnit?: (name: string, unit: string | null) => void }) {
  const measured = rows?.filter(m => m.name !== "ph"); // has no unit
  if (!measured?.length) return null;
  const open = measured.filter(m => m.unit === null).length;
  return <div className="md-units"><h3>{say(locale, "Units", "単位")}</h3>
    {onUnit && <p className={open ? undefined : "md-muted"} role="status">{open ? say(locale, `Choose the unit of ${open === 1 ? "1 column" : `${open} columns`} whose name doesn't say it. OCEAN never guesses units.`, `列名に単位がない${open}列の単位を選んでください。OCEANが単位を推測することはありません。`)
      : measured.some(m => m.options?.includes("°F")) ? say(locale, "Check that this is right. Values in °F are converted to °C.", "正しいか確認してください。°Fの値は°Cに換算されます。")
      : say(locale, "Check that these are right. Values are kept in these units and never converted.", "正しいか確認してください。値はこの単位のまま保存され、換算されません。")}</p>}
    <div className="md-table"><table><thead><tr><th scope="col">{say(locale, "Your column", "元の列名")}</th><th scope="col">{say(locale, "Measurement", "測定項目")}</th><th scope="col">{say(locale, "Unit", "単位")}</th></tr></thead>
      <tbody>{measured.map(m => <tr key={m.name}><td>{m.column}</td><td>{measurementName(m.name, locale)}</td><td>{m.stated || !onUnit ? <>{m.unit}{m.stated && onUnit && <small>{say(locale, " from the file", "（ファイルより）")}</small>}</>
        : <select aria-label={say(locale, `Unit of ${m.column}`, `${m.column}の単位`)} className={m.unit === null ? "is-open" : undefined} value={m.unit ?? ""} {...off(busy)} onChange={(event) => onUnit(m.name, event.target.value || null)}>
          <option value="">{say(locale, "Not chosen", "未選択")}</option>{m.options?.map(unit => <option key={unit} value={unit}>{unit}</option>)}</select>}</td></tr>)}</tbody></table></div></div>;
}
/** Which sheet of an Excel file holds the table, when more than one has something in it. OCEAN never picks one. */
export function SheetChoice({ report, locale, busy, onColumns }: { report: Report; locale: Locale; busy: boolean; onColumns: (columns: ColumnChoices) => void }) {
  return <>{ALL_ROLES.map(role => { const sheets = report.sheets?.[role];
    return !!sheets?.names.length && <label key={role} className="md-field"><span>{say(locale, `Excel sheet for ${roleName(role, locale)}`, `${roleName(role, locale)}のExcelシート`)}</span>
      <select className={sheets.read === null ? "is-open" : undefined} value={sheets.read ?? ""} {...off(busy)} onChange={(event) => { if (event.target.value) onColumns({ [role]: { sheet: event.target.value } }); }}>
        {sheets.read === null && <option value="">{say(locale, "Choose a sheet", "シートを選択")}</option>}{sheets.names.map(name => <option key={name} value={name}>{name}</option>)}</select></label>; })}</>;
}
/** Which of the person's columns holds what, for names OCEAN doesn't know or reads wrongly. Open while a column is missing. */
export function ColumnTable({ report, chosen, locale, busy, onColumns }: { report: Report; chosen?: Role[]; locale: Locale; busy: boolean; onColumns: (columns: ColumnChoices) => void }) {
  const files = ALL_ROLES.flatMap(role => { const columns = report.columns?.[role]; return columns?.names.length || columns?.species ? [{ role, ...columns }] : []; });
  const missing = report.problems.some(p => p.code === "missing_column" || p.code === "chosen_column_gone" || p.code === "which_temperature" || p.code === "maybe_not_species" || p.code === "no_species_left");
  const [open, setOpen] = useState<boolean | null>(null); // null: the person hasn't opened or closed it
  if (!files.length) return null;
  return <details className="md-columns" open={open ?? missing}><summary onClick={(event) => { event.preventDefault(); setOpen(!(open ?? missing)); }}>{say(locale, "Columns", "列の対応")}</summary><div className="md-units">
    <p>{say(locale, "Correct any column OCEAN missed or misread. Your file isn't changed.", "認識されなかった列や誤って読み取られた列を修正できます。ファイルは変更されません。")}</p>
    {files.map(({ role, names, fields, read, made, species }) => <div key={role} className="md-table">{fields.length > 0 && <table><thead><tr><th scope="col">{roleName(role, locale)}</th><th scope="col">{say(locale, "Your column", "元の列名")}</th></tr></thead>
      <tbody>{fields.map(field => { const needed = report.problems.some(p => p.file === role && (p.code === "missing_column" && p.column === field || p.code === "which_temperature" && field === "temperature"));
        return <tr key={field}><td>{fieldName(field, locale, role)}{fieldName(field, locale, role).toLowerCase() !== field && <small> ({field})</small>}{needed && <small>{say(locale, " needed", "（必須）")}</small>}</td>
          <td><select aria-label={say(locale, `Column for ${fieldName(field, locale, role)} in ${roleName(role, locale)}`, `${roleName(role, locale)}：${fieldName(field, locale, role)}の列`)} className={needed ? "is-open" : undefined} value={read[field] ?? ""} {...off(busy)} onChange={(event) => { setOpen(true); onColumns({ [role]: { [field]: event.target.value } }); }}>
            <option value="">{needed ? say(locale, "Choose a column", "列を選択") : say(locale, "Not in this file", "このファイルにはない")}</option>{[...new Set(names)].map(name => <option key={name} value={name}>{name}</option>)}{made?.field === field && made.value && <option value={made.value}>{field === "site" ? say(locale, `Whole file: ${made.value.slice(1)}`, `ファイル全体：${made.value.slice(1)}`) : madeName(field, locale)}</option>}</select></td></tr>; })}</tbody></table>}
      {species && <fieldset className="md-species"><legend>{say(locale, "Columns read as species. Untick those that aren't.", "種として読み取った列。種でない列は、チェックを外してください。")}</legend>
        <div>{species.names.map(name => <label key={name}><input type="checkbox" checked={!species.left_out.includes(name)} {...off(busy)} onChange={(event) => { if (busy) return; setOpen(true); onColumns({ [role]: { ["not:" + name]: event.target.checked ? null : "" } }); }} /> {name}</label>)}</div>
        {species.more > 0 && <p className="md-muted">{say(locale, `${count(species.more)} more ${species.more === 1 ? "isn't" : "aren't"} listed.`, `ほかに${count(species.more)}列あります（一覧には表示しません）。`)}</p>}</fieldset>}
      {chosen?.includes(role) && <button type="button" className="text-button" {...off(busy)} onClick={() => onColumns({ [role]: Object.fromEntries([...fields, ...(species?.left_out ?? []).map(name => "not:" + name)].map(field => [field, null])) })}>{say(locale, "Undo my choices", "選択を元に戻す")}<span className="md-sr"> {roleName(role, locale)}</span></button>}</div>)}
  </div></details>;
}
/** What making a missing column from others means, as a choice and as a sentence. */
const madeName = (field: string, locale: Locale) => field === "station" ? say(locale, "Taken from the cast ID", "キャストIDから読み取る") : say(locale, "One cast per station and day", "観測点と日付ごとに1回の観測とする");
/** Offered where a CTD file has no station or cast column but its other columns say it. Never done without the person's yes. */
export function MadeColumn({ report, locale, busy, onColumns }: { report: Report; locale: Locale; busy: boolean; onColumns: (columns: ColumnChoices) => void }) {
  const columns = report.columns?.profiles, made = columns?.made;
  if (!made?.example || columns!.read[made.field] === made.value) return null;
  const [from, to] = made.example;
  return <div className="md-notice"><p>{made.field === "station" ? say(locale, `Your file has no station column. OCEAN can take the station from the cast ID, without its date: “${from}” gives “${to}”.`, `ファイルに観測点の列がありません。キャストIDから日付を除いて観測点とすることができます：「${from}」→「${to}」`)
    : say(locale, `Your file has no cast ID column. OCEAN can count the rows of one station on one day as one cast: “${from}” gives “${to}”. Two casts at a station on the same day would become one.`, `ファイルにキャストIDの列がありません。同じ観測点・同じ日の行を1回の観測とすることができます：「${from}」→「${to}」。同じ日に同じ観測点で2回観測した場合は、1回にまとめられます。`)}</p>
    <button type="button" className="button secondary" {...off(busy)} onClick={() => onColumns({ profiles: { [made.field]: made.value } })}>{made.field === "station" ? say(locale, "Take it from the cast ID", "キャストIDから読み取る") : say(locale, "One cast per station and day", "観測点と日付ごとに1回とする")}</button></div>;
}
/** Where the file puts each site, so that a wrong coordinate is seen. The list says the same without the map. */
export function SiteMap({ kind = "edna", sites = [], locale }: { kind?: Kind; sites?: CheckedSite[]; locale: Locale }) {
  const placed = sites.filter((s): s is CheckedSite & { lat: number; lon: number } => s.lat != null && s.lon != null);
  if (!placed.length) return null;
  const away = placed.filter(s => !aroundJapan(s)), without = sites.length - placed.length;
  const ctd = kind === "ctd";
  const samples = (s: CheckedSite) => kind === "logger" ? say(locale, `${count(s.samples)} ${s.samples === 1 ? "reading" : "readings"}`, `記録 ${count(s.samples)} 件`) : ctd ? say(locale, `${count(s.samples)} ${s.samples === 1 ? "cast" : "casts"}`, `観測 ${count(s.samples)} 回`) : say(locale, `${count(s.samples)} ${s.samples === 1 ? "sample" : "samples"}`, `${count(s.samples)} 試料`);
  return <div className="md-map"><h3>{ctd ? say(locale, "Where your stations are", "観測点の位置") : say(locale, "Where your sites are", "地点の位置")}</h3>
    <CatalogueMap locale={locale} height={300} label={ctd ? say(locale, "Map of the stations in your file", "ファイル内の観測点の地図") : say(locale, "Map of the sites in your file", "ファイル内の地点の地図")}
      layers={{ areas: [], places: [], sites: placed.map(s => ({ lat: s.lat, lon: s.lon, count: s.samples, own: true, label: `${s.site} (${s.lat}, ${s.lon}) · ${samples(s)}` })) }} />
    <p className="md-muted">{ctd ? say(locale, "Check that each station is where you expect it.", "各観測点が正しい位置にあるか確認してください。") : say(locale, "Check that each site is where you expect it.", "各地点が正しい位置にあるか確認してください。")}
      {without > 0 && say(locale, ` ${count(without)} ${ctd ? "station" : "site"}${without === 1 ? " isn't" : "s aren't"} on the map, usually because the file has no coordinates for ${without === 1 ? "it" : "them"}.`, `${count(without)}${ctd ? "観測点" : "地点"}は、主にファイルに座標がないため、地図に表示されません。`)}</p>
    {away.length > 0 && <p className="md-away"><TriangleAlert size={16} aria-hidden="true" /><span>{say(locale, `Not near Japan: ${away.slice(0, 5).map(s => `${s.site} (${s.lat}, ${s.lon})`).join("; ")}${away.length > 5 ? "…" : ""}. If that's wrong, check the latitude and longitude. The background map covers Japan only.`,
      `日本周辺にない${ctd ? "観測点" : "地点"}：${away.slice(0, 5).map(s => `${s.site}（${s.lat}, ${s.lon}）`).join("、")}${away.length > 5 ? "…" : ""}。誤りの場合は、緯度と経度を確認してください。背景地図は日本のみに対応しています。`)}</span></p>}
    <details><summary>{ctd ? say(locale, "Coordinates of each station", "各観測点の座標") : say(locale, "Coordinates of each site", "各地点の座標")}</summary><div className="md-table"><table><thead><tr><th scope="col">{ctd ? say(locale, "Station", "観測点") : say(locale, "Site", "地点")}</th><th scope="col">{say(locale, "Latitude", "緯度")}</th><th scope="col">{say(locale, "Longitude", "経度")}</th></tr></thead>
      <tbody>{sites.map(s => <tr key={s.site}><td>{s.site}</td><td>{s.lat ?? "–"}</td><td>{s.lon ?? "–"}</td></tr>)}</tbody></table></div></details>
  </div>;
}
/** What the check counted, in the order shown. */
function counts({ summary: s }: Report, locale: Locale): [string, string][] {
  const shown: [string, string][] = [];
  if (s.casts !== undefined) shown.push([say(locale, "Casts", "観測回数"), count(s.casts)], [say(locale, "Stations", "観測点"), count(s.stations)],
    [say(locale, "Dates", "期間"), s.first ? `${day(s.first, locale)} – ${day(s.last, locale)}` : "–"], [say(locale, "Rows", "行数"), count(s.depths)],
    [say(locale, "Deepest", "最大水深"), s.max_depth != null ? s.measurements?.find(m => m.name === "depth_m")?.unit ? `${s.max_depth} m` : String(s.max_depth) : "–"], [say(locale, "With coordinates", "座標あり"), count(s.with_coordinates)]);
  if (s.readings !== undefined) shown.push([say(locale, "Loggers", "ロガー"), count(s.loggers)], [say(locale, "Sites", "地点"), count(s.sites)], [say(locale, "Dates", "期間"), s.first ? `${day(s.first, locale)} – ${day(s.last, locale)}` : "–"],
    [say(locale, "Readings", "記録数"), count(s.readings)], [say(locale, "Time between readings", "記録間隔"), s.interval ? [...new Set(s.interval.map(seconds => every(seconds, locale)))].join(" – ") : "–"],
    ...(s.mean !== undefined ? [[say(locale, "Mean", "平均"), `${s.mean} °C`], [say(locale, "Lowest and highest", "最低・最高"), `${s.min} – ${s.max} °C`]] as [string, string][] : []), [say(locale, "Sites with coordinates", "座標のある地点"), count(s.with_coordinates)]);
  if (s.samples !== undefined) shown.push([say(locale, "Samples", "試料"), count(s.samples)], [say(locale, "Sites", "地点"), count(s.sites)],
    [say(locale, "Dates", "期間"), s.first ? `${day(s.first, locale)} – ${day(s.last, locale)}` : "–"], [say(locale, "With coordinates", "座標あり"), count(s.with_coordinates)], [say(locale, "Controls", "対照"), count(s.controls)]);
  if (s.detections !== undefined) shown.push([say(locale, "Species or groups", "分類群"), count(s.taxa)], [say(locale, "Detections", "検出"), count(s.detections)]);
  if (s.samples_without_detections !== undefined) shown.push([say(locale, "Samples with no detections", "検出なしの試料"), count(s.samples_without_detections)]);
  return shown;
}

/** The names in the file beside OCEAN's. Only the person accepts a different name; the file never changes. */
export function Names({ rows, total, locale, busy, failure, onAnswer }: { rows: NameRow[] | null | undefined; total: number; locale: Locale; busy: boolean; failure: ReactNode; onAnswer: (names: NameAnswers) => void }) {
  const heading = <h2 id="md-names" tabIndex={-1}>{say(locale, "Species names", "種名の照合")}</h2>;
  if (!rows) return <section className="md-panel" aria-labelledby="md-names">{heading}
    <p className="md-muted">{say(locale, "The names couldn't be compared with OCEAN's right now. They are kept as you wrote them. Reload the page to try again.", "現在、OCEANの種名と照合できません。種名は記載のまま保存されています。ページを再読み込みしてお試しください。")}</p></section>;
  const having = (...states: NameRow["status"][]) => rows.filter(row => states.includes(row.status));
  const ask = having("ask"), answered = having("used", "kept"), unknown = having("unknown"), matched = having("same", "used");
  const samples = (row: NameRow) => say(locale, `in ${count(row.samples)} ${row.samples === 1 ? "sample" : "samples"}`, `${count(row.samples)} 試料`);
  const sci = (name: string) => <em className={/[a-z]/i.test(name) ? "md-sci" : "md-sci is-upright"}>{name}</em>;
  const rank = (value: string) => rankLabel(value, locale).toLowerCase();
  const use = (row: NameRow) => <button type="button" className="button secondary" {...off(busy)} onClick={() => onAnswer({ [row.name]: row.suggestion!.name })}>{say(locale, "Use OCEAN's name", "OCEANの種名を使う")}<span className="md-sr"> {row.suggestion!.name}</span></button>;
  const keep = (row: NameRow) => <button type="button" className="text-button" {...off(busy)} onClick={() => onAnswer({ [row.name]: null })}>{say(locale, "Keep as written", "記載のまま")}<span className="md-sr"> {row.name}</span></button>;
  return <section className="md-panel" aria-labelledby="md-names">{heading}
    <p className="md-names-sum">{say(locale, `${count(matched.length)} of ${count(rows.length)} names match OCEAN's.`, `${count(rows.length)}件中${count(matched.length)}件がOCEANの種名と一致しています。`)}
      {ask.length > 0 && <> <strong>{say(locale, `${count(ask.length)} ${ask.length === 1 ? "needs" : "need"} your answer.`, `${count(ask.length)}件の確認が必要です。`)}</strong></>}</p>
    <p className="md-muted">{say(locale, "You can answer now or later. Your file isn't changed.", "回答は後からでもできます。ファイルは変更されません。")}</p>
    {ask.length > 0 && <ul className="md-names">{ask.map(row => <li key={row.name}>
      <div><p>{sci(row.name)} <small>{samples(row)}</small></p><p>{say(locale, "Did you mean ", "もしかして：")}{sci(row.suggestion!.name)}{row.suggestion!.rank !== "species" && ` (${rank(row.suggestion!.rank)})`}{say(locale, "?", "")}</p></div>
      <div className="md-actions">{use(row)}{keep(row)}</div></li>)}</ul>}
    {ask.length > 3 && <button type="button" className="button secondary" {...off(busy)} onClick={() => onAnswer(acceptAll(rows))}>{say(locale, "Use all suggestions", "すべての候補を使う")}</button>}
    {failure}
    {answered.length > 0 && <details open={answered.length <= 5}><summary>{say(locale, `Answered (${count(answered.length)})`, `回答済み（${count(answered.length)}）`)}</summary><ul className="md-names">{answered.map(row => <li key={row.name}>
      <div><p>{sci(row.name)} <small>{samples(row)}</small></p><p>{row.status === "used" ? <>{say(locale, "Counts as ", "OCEANの種名：")}{sci(row.match!.name)}</> : say(locale, "Kept as written", "記載のまま")}</p></div>
      <div className="md-actions">{row.status === "used" ? keep(row) : use(row)}</div></li>)}</ul></details>}
    {unknown.length > 0 && <details open={unknown.length <= 20}><summary>{say(locale, `Not in OCEAN (${count(unknown.length)})`, `OCEANにない種名（${count(unknown.length)}）`)}</summary>
      <p className="md-muted">{say(locale, "These are kept as written. OCEAN has no record of them, or knows them by another name.", "記載のまま保存されます。OCEANに記録がないか、別の名前で登録されています。")}</p>
      <ul className="md-names is-plain">{unknown.map(row => <li key={row.name}><p>{sci(row.name)} <small>{samples(row)}</small></p></li>)}</ul></details>}
    {matched.length > 0 && <details><summary>{say(locale, `Matching (${count(matched.length)})`, `一致（${count(matched.length)}）`)}</summary>
      <ul className="md-names is-plain">{matched.map(row => <li key={row.name}><p>{sci(row.match!.name)} <small>{[row.match!.rank !== "species" ? rank(row.match!.rank) : "", row.match!.family !== row.match!.name ? row.match!.family : "", samples(row)].filter(Boolean).join(" · ")}</small></p></li>)}</ul></details>}
    {total > rows.length && <p className="md-muted">{say(locale, `Only the ${count(rows.length)} most common of ${count(total)} names were compared.`, `${count(total)}件のうち、検出の多い${count(rows.length)}件のみ照合しました。`)}</p>}
  </section>;
}

function DetailsForm({ data, locale, busy, saving, failure, unsaved, onSave }: { data: Dataset; locale: Locale; busy: boolean; saving: boolean; failure: ReactNode; unsaved: { current: Partial<Details> | null }; onSave: (details: Partial<Details>) => Promise<boolean> }) {
  const initial: Details = { time_zone: data.details.time_zone ?? null, collected_by: data.details.collected_by ?? "", method: data.details.method ?? "", notes: data.details.notes ?? "" };
  // Only what the person changed is kept and sent, so that this page never undoes what was saved from another one.
  const [edited, setEdited] = useState<Partial<Details>>({}), form = { ...initial, ...edited };
  const without = (now: Partial<Details>, old: Partial<Details>) => Object.fromEntries(Object.entries(now).filter(([key, value]) => value !== old[key as keyof Details])) as Partial<Details>;
  useEffect(() => setEdited(now => without(now, initial)), [data.details]); // eslint-disable-line react-hooks/exhaustive-deps
  const changes = without(edited, initial), changed = Object.keys(changes).length > 0, draft = data.status === "draft";
  unsaved.current = changed ? changes : null;
  const set = (change: Partial<Details>) => setEdited(now => ({ ...now, ...change }));
  const send = async (details: Partial<Details>) => { if (await onSave(details)) setEdited(now => without(now, details)); };
  return <form className="md-panel" onSubmit={(event) => { event.preventDefault(); if (changed) void send(changes); }}><h2>{say(locale, "About this data", "このデータについて")}</h2>
    <label className="md-field"><span>{zoneLabel(data.kind, locale)}</span>
      {/* The time zone changes how the files are read, so a draft is checked again as soon as it is chosen. */}
      <select id="md-zone" {...asked(data.report)} value={form.time_zone ?? ""} disabled={!draft} {...off(busy)} onChange={(event) => { if (busy) return; const time_zone = (event.target.value || null) as Details["time_zone"]; set({ time_zone }); void send({ time_zone }); }}>
        <option value="">{say(locale, "Not chosen", "未選択")}</option><option value="Asia/Tokyo">{say(locale, "Japan time", "日本時間")}</option><option value="UTC">UTC</option></select></label>
    <label className="md-field"><span>{data.kind !== "edna" ? say(locale, "Measured by", "観測者・機関") : say(locale, "Collected by", "採取者・機関")}</span><input value={form.collected_by} maxLength={300} onChange={(event) => set({ collected_by: event.target.value })} /></label>
    <label className="md-field"><span>{data.kind !== "edna" ? say(locale, "Instrument and method", "測器・観測方法") : say(locale, "Sampling and laboratory method", "採水・分析方法")}</span><textarea rows={2} value={form.method} maxLength={1000} onChange={(event) => set({ method: event.target.value })}
      placeholder={data.kind === "logger" ? say(locale, "For example: model of the logger, how it was fixed, last calibration", "例：ロガーの機種、固定方法、最終校正日") : data.kind === "ctd" ? say(locale, "For example: model of the CTD, last calibration, averaged every 0.5 m", "例：CTDの機種、最終校正日、0.5 mごとに平均") : say(locale, "For example: 1 L filtered through Sterivex, MiFish primers", "例：1 LをSterivexでろ過、MiFishプライマー")} /></label>
    <label className="md-field"><span>{say(locale, "Notes", "メモ")}</span><textarea rows={2} value={form.notes} maxLength={2000} onChange={(event) => set({ notes: event.target.value })} /></label>
    {failure}
    <button type="submit" className="button secondary" {...off(!changed || busy)}>{saving ? say(locale, "Saving…", "保存中…") : say(locale, "Save details", "詳細を保存")}</button>
  </form>;
}
