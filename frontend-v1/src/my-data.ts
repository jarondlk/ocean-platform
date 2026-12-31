/** A person's own datasets: calls to the service, page addresses, and the check report in words. */
import type { Locale } from "./model.ts";
import { mySiteId, parseSite, type EdnaSitePage, type OwnTaxon } from "./edna-model.ts";
import { parseCast, parseStation, type CtdCast, type CtdStationPage, type OwnStationRow } from "./ctd-model.ts";
import templates from "./my-data-templates.json" with { type: "json" };

export type Kind = "edna" | "ctd" | "logger";
export type Role = "samples" | "detections" | "profiles" | "temperatures";
/** The files each type of dataset has. */
export const ROLES: Readonly<Record<Kind, readonly Role[]>> = { edna: ["samples", "detections"], ctd: ["profiles"], logger: ["temperatures"] };
export const TEMPLATES: Readonly<Record<Role, string>> = templates;
export type Problem = { code: string; level: "error" | "warning" | "note"; file: Role; column?: string; to?: string; count: number; examples: { row: number; value?: string }[] };
export type Summary = { samples?: number; sites?: number; controls?: number; with_coordinates?: number; first?: string | null; last?: string | null;
  detections?: number; taxa?: number; reads?: number; samples_without_detections?: number;
  casts?: number; stations?: number; depths?: number; max_depth?: number | null; measurements?: Measurement[];
  readings?: number; loggers?: number; /** The shortest and longest usual time between two readings, in seconds. */ interval?: [number, number] | null; mean?: number; min?: number; max?: number; /** The time zone in which the days are counted. */ zone?: string };
/** One measured column of a CTD or logger file. `stated`: its name says the unit; otherwise the person chooses from `options`. */
export type Measurement = { name: string; column: string; unit: string | null; stated: boolean; values: number; options?: string[] };
export type Units = Record<string, string | null>;
export type Cast = { key: string; cast: string; station: string; date: string | null; lat: number | null; lon: number | null; depths: number; max_depth: number };
/** `every`: only each nth depth is given, for casts with more depths than a chart can show. */
export type Profile = Cast & { every: number; depthsAt: number[]; measurements: { name: string; unit: string | null; values: (number | null)[] }[] };
export type Logger = { key: string; site: string; logger: string; /** The shallowest and the deepest, or none. */ depths: number[]; readings: number; interval: number | null; first: string; last: string; mean: number; min: number; max: number };
export type Daily = { date: string[]; readings: number[]; mean: number[]; min: number[]; max: number[] };
/** `daily`: of the chosen logger, the last days of `days` where there are too many. */
export type Loggers = { loggers: Logger[]; zone: string; chosen: Logger; days: number; daily: Daily };
export type Casts = { casts: Cast[]; total: number; profile: Profile };
export type Details = { time_zone: "Asia/Tokyo" | "UTC" | null; collected_by: string; method: string; notes: string };
/** The public services satellite temperature can come from (api/user_data_satellite.py), the usual one first. */
export const SATELLITE_SOURCES: Record<string, { name: string; reach: number; about: [string, string] }> = {
  mur: { name: "MUR", reach: 5, about: ["about 1 km, from June 2002", "約1 km・2002年6月以降"] },
  blended: { name: "NOAA Geo-Polar Blended", reach: 5, about: ["about 5 km, from September 2002", "約5 km・2002年9月以降"] },
  oisst: { name: "NOAA OISST", reach: 25, about: ["about 25 km, from September 1981", "約25 km・1981年9月以降"] },
};
export const satelliteSource = (id: string | null | undefined) => SATELLITE_SOURCES[id ?? "mur"] ?? { name: id!, reach: 25, about: ["", ""] as [string, string] };

/** Satellite temperatures looked up so far, in samples. `later`: days too recent for the satellite product. */
export type Satellite = { source: string; total: number; done: number; found: number; later: number };
export type DatasetRow = { id: string; name: string; kind: Kind; status: "draft" | "ready" | "off"; /** Whether Ask OCEAN may use it. */ chat?: boolean; /** Null until the person asks for it. */ satellite?: Satellite | null; version: number; created: string; updated: string; summary: Summary; bytes: number };
export type KnownName = { name: string; rank: string; family: string | null };
/** One name from the file. `match` is the OCEAN name in use; `suggestion` is a close one that needs the person's answer. */
export type NameRow = { name: string; samples: number; status: "same" | "used" | "kept" | "ask" | "unknown"; match: KnownName | null; suggestion: KnownName | null };
export type NameAnswers = Record<string, string | null>;
export type OwnSiteRow = { dataset: string; dataset_name: string; key: string; site: string; samples: number; lat?: number | null; lon?: number | null };
/** A site found by the check, with the middle of the coordinates written for it. */
export type CheckedSite = { key?: string; site: string; samples: number; lat?: number | null; lon?: number | null };
export type Dataset = DatasetRow & { sites?: CheckedSite[]; names?: NameRow[] | null; /** Stands for the files as checked; sent back when they are accepted. */ token?: string; details: Partial<Details>; /** The files the person chose columns for. */ columns_chosen?: Role[]; report: Report; files: StoredFile[]; /** The person's other datasets that hold the same file. */ also_in?: { role: Role; id: string; name: string }[]; /** New files waiting to replace the saved ones, checked together with those that stay. */ replacement?: Replacement | null };
export type StoredFile = { role: Role; filename: string; bytes: number };
/** What the person can choose in one file: its column names, what OCEAN looks for, and which column is read as what. */
export type FileColumns = { names: string[]; fields: string[]; read: Record<string, string>; /** The columns of numbers read as species, those the person said are none, and how many more there are than can be listed. */ species?: { names: string[]; left_out: string[]; more: number }; /** A column the file lacks that can be made from others: its choice, and one example. */ made?: { field: string; value: string; example: [string, string] | null }; /** The orders in which dates such as 06/01/24 can be read, where the file doesn't settle it, and the one chosen. */ orders?: { options: string[]; read: string | null } };
/** The sheets of an Excel file with something in them, when there are several, and the one read. */
export type FileSheets = { names: string[]; read: string | null };
/** The person's choices, with the sheet under "sheet", and "" under "not:" and its name for a column that is no species: "" for "not in this file", null for what OCEAN recognises by itself. */
export type ColumnChoices = Partial<Record<Role, Record<string, string | null>>>;
export type Report = { ok: boolean; problems: Problem[]; summary: Summary; columns?: Partial<Record<Role, FileColumns>>; sheets?: Partial<Record<Role, FileSheets>> };
export type Replacement = { token?: string; columns_chosen?: Role[]; files: StoredFile[]; time_zone: Details["time_zone"]; report: Report; sites?: CheckedSite[] };
export type Listing = { datasets: DatasetRow[]; usage: { datasets: number; bytes: number }; limits: { datasets: number; bytes: number; file_bytes: number; draft_days: number } };
export type Failure = "access" | "missing" | "too_large" | "storage_full" | "too_many_datasets" | "empty_file" | "has_problems" | "anemone_unreadable" | "anemone_too_large" | "anemone_no_samples" | "anemone_no_species" | "too_many_lookups" | "satellite_unavailable" | "too_many_choices" | "files_replaced" | "files_changed" | "changed_elsewhere" | "invalid_names" | "busy" | "unavailable";
export type Result<T> = { ok: true; value: T } | { ok: false; reason: Failure };
type Fetcher = (path: string, init?: RequestInit) => Promise<Response>;

export const MAX_FILE = 10 * 1024 * 1024;
export const say = (locale: Locale, en: string, ja: string) => locale === "en" ? en : ja;

/** The same rule for a person's data and OCEAN's; `own`: beside the person's data, which says so. */
export const utcDays = (locale: Locale, own = true) => say(locale, `Days and months are counted in UTC${own ? ", as for OCEAN's data" : ""}. A sample taken in Japan before 9:00 in the morning counts on the day before.`, `日付と月は、${own ? "OCEANのデータと同じく" : ""}UTC（協定世界時）で数えます。日本で朝9時より前に採水した試料は、前日として数えられます。`);

const CODES: readonly Failure[] = ["storage_full", "too_many_datasets", "empty_file", "has_problems", "anemone_unreadable", "anemone_too_large", "anemone_no_samples", "anemone_no_species", "too_many_lookups", "satellite_unavailable", "too_many_choices", "files_changed", "invalid_names"];
/** The page offers none of these actions in that state, so another tab changed it. */
const ELSEWHERE = ["not_a_draft", "still_a_draft"];
async function call<T>(fetcher: Fetcher, name: string, body: object, read: (value: any) => T | undefined): Promise<Result<T>> {
  let response: Response;
  try { response = await fetcher("/my-data/" + name, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }); }
  catch { return { ok: false, reason: "unavailable" }; }
  let value: any;
  try { value = await response.json(); } catch { value = null; }
  if (response.ok) { const result = value && read(value); return result ? { ok: true, value: result } : { ok: false, reason: "unavailable" }; }
  const code = value?.error?.code;
  return { ok: false, reason: response.status === 401 || response.status === 403 ? "access" : response.status === 404 ? "missing"
    : response.status === 413 ? "too_large" : response.status === 429 ? "busy" : CODES.includes(code) ? code : ELSEWHERE.includes(code) ? "changed_elsewhere" : "unavailable" };
}
const dataset = (value: any): Dataset | undefined => value.dataset && typeof value.dataset.id === "string" && Array.isArray(value.dataset.report?.problems) && Array.isArray(value.dataset.files) ? value.dataset : undefined;

/** What was read from an ANEMONE folder. `without_file`: samples whose folder has no list of species. */
export type Folder = { samples: number; without_file: number };
const MAX_FOLDER = 7 * 1024 * 1024; // of the files sent; they are encoded twice on the way
/** The few small files OCEAN reads from a chosen ANEMONE folder, in one piece. The sequence files beside them stay on the computer. */
export async function anemoneBundle(files: readonly File[], read: (file: File) => Promise<string>): Promise<Result<string>> {
  const wanted = files.filter(file => /^(sample\.tsv(\.xz)?|community_qc3nn_target\.tsv(\.xz)?|README\.txt)$/.test(file.name));
  if (!wanted.some(file => file.name.startsWith("sample."))) return { ok: false, reason: "anemone_no_samples" };
  if (!wanted.some(file => file.name.startsWith("community_"))) return { ok: false, reason: "anemone_no_species" };
  if (wanted.reduce((sum, file) => sum + file.size, 0) > MAX_FOLDER) return { ok: false, reason: "anemone_too_large" };
  const bundle: Record<string, string> = {};
  try {
    for (let i = 0; i < wanted.length; i += 50) await Promise.all(wanted.slice(i, i + 50).map(async file => { bundle[file.webkitRelativePath || file.name] = await read(file); }));
  } catch { return { ok: false, reason: "unavailable" }; }
  // Folder names can be in Japanese, which btoa doesn't take.
  const value = btoa(JSON.stringify(bundle).replace(/[^\x00-\x7f]/g, c => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0")));
  return value.length * 3 / 4 > MAX_FILE ? { ok: false, reason: "anemone_too_large" } : { ok: true, value };
}
const count = (value: number) => value.toLocaleString("en");
export const folderText = ({ samples, without_file }: Folder, locale: Locale) => say(locale, `${count(samples)} ${samples === 1 ? "sample was" : "samples were"} read from the ANEMONE folder.`, `ANEMONEのフォルダから${count(samples)}試料を読み取りました。`)
  + (without_file ? " " + say(locale, `${count(without_file)} ${without_file === 1 ? "has" : "have"} no species file (community_qc3nn_target) and ${without_file === 1 ? "counts as a sample" : "count as samples"} where nothing was detected. If a download was incomplete, add the missing files and choose the folder again.`,
    `${count(without_file)}試料には種のファイル（community_qc3nn_target）がなく、検出なしの試料として数えます。ダウンロードが途中だった場合は、不足のファイルを追加してフォルダを選び直してください。`) : "");

export function createMyDataClient(fetcher: Fetcher) {
  return {
    list: () => call<Listing>(fetcher, "list", {}, v => Array.isArray(v.datasets) && v.usage && v.limits ? v : undefined),
    create: (name: string, kind: Kind = "edna") => call(fetcher, "create", { name, kind }, dataset),
    get: (id: string) => call(fetcher, "get", { id }, dataset),
    upload: (id: string, role: Role, filename: string, content: string, replace = false) => call(fetcher, "upload", { id, role, filename: filename.slice(0, 255), content, ...(replace ? { replace } : {}) }, dataset),
    /** A folder of ANEMONE's (see `anemoneBundle`), which gives both files. */
    folder: (id: string, content: string, replace = false) => call<{ dataset: Dataset; folder: Folder }>(fetcher, "upload", { id, role: "anemone", filename: "anemone", content, ...(replace ? { replace } : {}) },
      v => { const row = dataset(v); return row && typeof v.folder?.samples === "number" ? { dataset: row, folder: v.folder } : undefined; }),
    /** Check the waiting files again with a time zone (undefined leaves it as it is), put them in place of the saved ones, or drop them. */
    replace: (id: string, action: "check" | "use" | "cancel", time_zone?: Details["time_zone"], units?: Units, token?: string, columns?: ColumnChoices) => call(fetcher, "replace", { id, action, ...(action === "use" && token ? { token } : {}), ...(action === "check" ? { ...(time_zone !== undefined ? { time_zone } : {}), ...(units ? { units } : {}), ...(columns ? { columns } : {}) } : {}) }, dataset),
    update: (id: string, change: { name?: string; status?: "ready" | "off"; details?: Details; names?: NameAnswers; chat?: boolean; units?: Units; columns?: ColumnChoices; token?: string }) => call(fetcher, "update", { id, ...change }, dataset),
    download: (id: string, role: Role) => call<{ filename: string; content: string }>(fetcher, "download", { id, role }, v => typeof v.content === "string" && typeof v.filename === "string" ? v : undefined),
    sites: () => call<OwnSiteRow[]>(fetcher, "sites", {}, v => Array.isArray(v.sites) ? v.sites : undefined),
    site: (id: string, key: string) => call<EdnaSitePage>(fetcher, "site", { id, key }, v => {
      const address = mySiteId(id, key);
      try { return parseSite({ ...v, id: address, own: { dataset: id, name: v.dataset_name, unmatched: v.unmatched, method: v.method ?? "", collectedBy: v.collected_by ?? "" }, limits: [], sources: [{ name: v.dataset_name, url: null }] }, address); } catch { return undefined; }
    }),
    satellite: (id: string, on: boolean, version?: number, source?: string) => call(fetcher, "satellite", { id, on, ...(version ? { version } : {}), ...(source ? { source } : {}) }, dataset),
    taxon: (name: string) => call<OwnTaxon[]>(fetcher, "taxon", { name }, v => v.name === name && Array.isArray(v.datasets) ? v.datasets : undefined),
    /** A CTD dataset's casts, with the profile of one: the first unless `key` says which. */
    casts: (id: string, key?: string) => call<Casts>(fetcher, "casts", { id, ...(key ? { key } : {}) }, v => {
      const p = v.profile, lists = p && Array.isArray(p.depth_values) && Array.isArray(p.measurements);
      return Array.isArray(v.casts) && lists ? { casts: v.casts, total: v.total, profile: { ...p, depthsAt: p.depth_values } } : undefined;
    }),
    /** A logger dataset's loggers, with the daily temperatures of one: the first unless `key` says which. */
    logger: (id: string, key?: string) => call<Loggers>(fetcher, "logger", { id, ...(key ? { key } : {}) }, v => {
      const chosen = Array.isArray(v.loggers) && v.loggers.find((one: Logger) => one.key === v.chosen);
      return chosen && (["date", "readings", "mean", "min", "max"] as const).every(name => Array.isArray(v.daily?.[name])) ? { ...v, chosen } : undefined;
    }),
    stations: () => call<OwnStationRow[]>(fetcher, "stations", {}, v => Array.isArray(v.stations) ? v.stations : undefined),
    station: (id: string, key: string) => call<CtdStationPage>(fetcher, "station", { id, key }, v => {
      const address = mySiteId(id, key);
      try { return v.id === key ? parseStation({ ...v, id: address, own: { dataset: id, name: v.dataset_name, method: v.method ?? "", collectedBy: v.collected_by ?? "" } }, address) : undefined; } catch { return undefined; }
    }),
    stationCast: (id: string, key: string, cast: string) => call<CtdCast>(fetcher, "station-cast", { id, key, cast }, v => {
      const address = mySiteId(id, key);
      try { return v.station === key ? parseCast({ ...v, station: address }, address, cast) : undefined; } catch { return undefined; }
    }),
    remove: (id: string) => call<{ deleted: boolean }>(fetcher, "delete", { id }, v => typeof v.deleted === "boolean" ? v : undefined),
  };
}
export type MyDataClient = ReturnType<typeof createMyDataClient>;

const MAX_ANSWERS = 300; // keeps one request well under the host's 64 KB
export const acceptAll = (names: readonly NameRow[]): NameAnswers =>
  Object.fromEntries(names.filter(row => row.status === "ask" && row.suggestion).slice(0, MAX_ANSWERS).map(row => [row.name, row.suggestion!.name]));

const ID = /^[0-9a-f]{32}$/;
/** An answer's source that is one of the person's own datasets carries its id: "my-data-<dataset>". */
export const ownSource = (id: unknown): string | null => typeof id === "string" && id.startsWith("my-data-") && ID.test(id.slice(8)) ? id.slice(8) : null;
export const listUrl = () => "/?view=data";
export const addUrl = () => "/?view=data&add=edna";
export const datasetUrl = (id: string) => `/?view=data&dataset=${id}`;
/** Open an address in another tab of the application: every tab listens for address changes. */
export const jump = (url: string) => { window.history.pushState(null, "", url); window.dispatchEvent(new PopStateEvent("popstate")); };
export type Place = { page: "list" } | { page: "add" } | { page: "dataset"; id: string };
export function placeFrom(search: string): Place {
  const query = new URLSearchParams(search), id = query.get("dataset") ?? "";
  return ID.test(id) ? { page: "dataset", id } : query.get("add") ? { page: "add" } : { page: "list" };
}

export function fileSize(bytes: number): string {
  return bytes < 1024 ? `${bytes} B` : bytes < 1024 * 1024 ? `${Math.round(bytes / 1024)} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
export const roleName = (role: Role, locale: Locale) => role === "samples" ? say(locale, "Samples", "試料") : role === "detections" ? say(locale, "Detections", "検出") : role === "profiles" ? say(locale, "Profiles", "鉛直プロファイル") : say(locale, "Temperatures", "水温の記録");
export const kindName = (kind: Kind, locale: Locale) => kind === "ctd" ? say(locale, "CTD depth profiles", "CTDの鉛直プロファイル") : kind === "logger" ? say(locale, "Temperature loggers", "水温ロガー") : say(locale, "eDNA samples and detections", "環境DNAの試料と検出");
const MEASURED: Record<string, [string, string]> = { depth_m: ["Depth", "水深"], temperature: ["Temperature", "水温"], salinity: ["Salinity", "塩分"], oxygen: ["Dissolved oxygen", "溶存酸素"],
  oxygen_saturation: ["Oxygen saturation", "酸素飽和度"], chlorophyll: ["Chlorophyll", "クロロフィル"], turbidity: ["Turbidity", "濁度"], density: ["Density", "密度"], sigma_t: ["Sigma-t", "シグマt（σt）"], ph: ["pH", "pH"] };
const FIELDS: Record<string, [string, string]> = { sample_id: ["Sample ID", "試料ID"], site: ["Site", "地点"], collected_at: ["Collection date", "採水日"], time: ["Time of day", "時刻"], lat: ["Latitude", "緯度"], lon: ["Longitude", "経度"],
  water_temp_c: ["Water temperature (°C)", "水温（°C）"], volume_ml: ["Filtered volume (mL)", "ろ過量（mL）"], device: ["Device", "採水器具"], is_control: ["Negative control", "陰性対照"], project: ["Project", "プロジェクト"],
  taxon: ["Species or group", "種・分類群"], reads: ["Reads", "リード数"], cast_id: ["Cast ID", "キャストID"], station: ["Station", "観測点"], date: ["Date", "観測日"], clock: ["Time of day, if separate", "時刻（別の列の場合）"], logger_id: ["Logger", "ロガー"] };
/** What a column holds, in words. */
export const fieldName = (name: string, locale: Locale, role?: Role) => role === "temperatures" && name === "time" ? say(locale, "Date and time", "日時") : FIELDS[name]?.[locale === "en" ? 0 : 1] ?? measurementName(name, locale);
/** A measurement in words; the template's other column names stay as they are. */
export const measurementName = (name: string, locale: Locale) => MEASURED[name]?.[locale === "en" ? 0 : 1] ?? name;

const ORDERS_JA: Record<string, string> = { "month/day/year": "月/日/年", "day/month/year": "日/月/年", "year/month/day": "年/月/日" };
export const dateOrder = (order: string, locale: Locale) => locale === "ja" ? ORDERS_JA[order] ?? order : order;
const n = (count: number, one: string, many: string) => count === 1 ? one : many.replace("#", count.toLocaleString("en"));
/** One problem from the check, in plain words. An unknown code still says something useful. */
export function problemText(problem: Problem, locale: Locale): string {
  const orders = (problem.to ?? "").split(", ");
  const { code, count, column = "" } = problem, to = measurementName(problem.to ?? "", locale), c = count.toLocaleString("en"), field = fieldName(problem.to ?? "", locale, problem.file), logger = problem.file === "temperatures";
  const rows = n(count, "1 row", "# rows");
  const text: Record<string, [string, string]> = {
    missing_file: ["This file hasn't been added yet.", "このファイルはまだ追加されていません。"],
    excel_file: ["This Excel file couldn't be read. Open it in Excel, save it again as .xlsx or CSV, and choose the new file.", "このExcelファイルを読み取れませんでした。Excelで開いて.xlsxまたはCSV形式で保存し直し、そのファイルを選んでください。"],
    old_excel: ["This is an old Excel file (.xls) or one with a password. In Excel, save it as .xlsx without a password, and choose that file.", "古い形式のExcelファイル（.xls）か、パスワード付きのファイルです。Excelでパスワードなしの.xlsx形式で保存し、そのファイルを選んでください。"],
    not_a_workbook: ["This file isn't a table OCEAN can read. Save the table as .xlsx or CSV, and choose that file.", "OCEANで読み取れる表のファイルではありません。表を.xlsxまたはCSV形式で保存し、そのファイルを選んでください。"],
    excel_too_large: ["This Excel file is too large to read. Copy only the table into a new file, or split it into smaller datasets.", "Excelファイルが大きすぎて読み取れません。表だけを新しいファイルにコピーするか、複数のデータセットに分けてください。"],
    table_too_large: ["The table in this file holds more than 10 MB of text. Split it into smaller datasets.", "このファイルの表は、文字にすると10 MBを超えます。複数のデータセットに分けてください。"],
    several_sheets: [`More than one sheet has something in it (${problem.to}). Choose the one that holds this table.`, `内容のあるシートが複数あります（${problem.to}）。この表が入っているシートを選んでください。`],
    read_sheet: [`Read from the sheet “${problem.to}”.`, `シート「${problem.to}」から読み取りました。`],
    formula_without_result: ["The formula in this row has no saved result. Open the file in Excel, save it, and choose it again.", "この行の数式には、計算結果が保存されていません。Excelで開いて保存し、もう一度選んでください。"],
    merged_cells: [`${n(count, "1 group", "# groups")} of merged cells in the table: only the first cell of each holds the value. Unmerge them and fill in every cell.`, `表の中に結合されたセルが${c}か所あります。値は先頭のセルにしかありません。結合を解除し、すべてのセルに値を入力してください。`],
    hidden_rows: [`${n(count, "1 hidden row was", "# hidden rows were")} read too. If you don't want ${count === 1 ? "it" : "them"}, delete ${count === 1 ? "it" : "them"} from the file.`, `非表示の行も読み取りました：${c}行。不要な場合は、ファイルから削除してください。`],
    hidden_columns: [`${n(count, "1 hidden column was", "# hidden columns were")} read too (${to}). If you don't want ${count === 1 ? "it" : "them"}, delete ${count === 1 ? "it" : "them"} from the file.`, `非表示の列も読み取りました（${to}）。不要な場合は、ファイルから削除してください。`],
    hidden_sheet: [`The table was read from a hidden sheet, “${problem.to}”.`, `非表示のシート「${problem.to}」から表を読み取りました。`],
    unreadable: ["This file couldn't be read as a table. Save it as .xlsx or CSV (UTF-8) and try again.", "表として読み取れませんでした。.xlsxまたはCSV（UTF-8）で保存して、もう一度お試しください。"],
    open_quote: ["A quotation mark (\") in this row is never closed, so the rows after it can't be told apart. Remove it, or close it.", "この行の引用符（\"）が閉じられていないため、以降の行を区別できません。引用符を削除するか、閉じてください。"],
    excel_error: [`“${column}” holds an Excel error instead of a value in ${rows}. Correct the cell in Excel and save again.`, `「${column}」にExcelのエラー値がある行：${c}行。Excelでセルを直して保存し直してください。`],
    read_as_encoding: [`Read as ${to} text. If names look wrong, save the file as CSV (UTF-8).`, `文字コードを${to}として読み取りました。名前が正しく表示されない場合は、CSV（UTF-8）で保存し直してください。`],
    read_as_midday: [`${rows} without a time of day, read as midday.`, `時刻がないため正午として読み取った行：${c}行`],
    midnight_dates: [`${rows} with a date at 00:00 and no other time, read as a date without a time.`, `日付の時刻が00:00のみのため、時刻なしの日付として読み取った行：${c}行`],
    two_times: [`${rows} where the date holds one time and the time column another. The date's time is used.`, `日付に含まれる時刻と時刻の列が異なる行：${c}行。日付の時刻を使用します。`],
    time_unread: [`${rows} with a time that couldn't be read, so only the date is used. Write times as 14:30.`, `時刻を読み取れず、日付のみを使用する行：${c}行。時刻は「14:30」の形式で入力してください。`],
    no_depth: [`${rows} with 9999 as depth, a marker for missing data. ${count === 1 ? "It is" : "They are"} left out.`, `水深が欠測値（9999）のため、使用しない行：${c}行`],
    sites_not_listed: [`There are too many sites to list them all: ${n(count, "1 is", "# are")} left out of the site lists and the map. Their ${logger ? "readings" : "samples"} still count.`, `地点が多すぎるため、地点の一覧と地図に含まれない地点：${c}地点。${logger ? "記録" : "試料"}は集計に含まれます。`],
    no_rows: ["This file has no rows below its column names.", "列名の下にデータの行がありません。"],
    too_many_rows: ["This file has more than 300,000 rows. Split it into smaller datasets.", "30万行を超えています。複数のデータセットに分けてください。"],
    too_many_columns: ["This file has too many columns: up to 60, or 3,000 when each sample or species has its own column.", "列が多すぎます。上限は60列、試料または種ごとに列がある表では3,000列です。"],
    missing_column: logger ? column === "site" ? ["This file has no column for the site. Type the site's name below, or choose a column.", "このファイルに地点の列がありません。下に地点名を入力するか、列を選んでください。"]
      : [`No column was recognised as “${fieldName(column, "en", problem.file)}”. Choose it under “Columns”.`, `「${fieldName(column, "ja", problem.file)}」の列が見つかりません。「列の対応」で選んでください。`] : [`The column “${column}” is missing.`, `「${column}」列がありません。`],
    duplicate_column: [`The column “${column}” appears more than once.`, `「${column}」列が重複しています。`],
    nothing_to_make: column === "station" ? [`${rows} whose cast ID has no date with a station beside it, so the station can't be taken from it.`, `キャストIDが「日付＋観測点」の形でないため、観測点を読み取れない行：${c}行`]
      : [`${rows} without a station or a date, so the cast isn't clear.`, `観測点または日付がなく、観測を区別できない行：${c}行`],
    made_column: column === "station" ? ["The station was taken from the cast ID, without its date.", "観測点は、キャストIDから日付を除いて読み取りました。"]
      : ["Rows with the same station and day were read as one cast.", "観測点と日付が同じ行を1回の観測として読み取りました。"],
    chosen_column_gone: [`You chose “${column}” for “${field}”, but this file has no such column.`, `「${field}」に選んだ「${column}」列は、このファイルにありません。`],
    ignored_column: [`The column “${column}” isn't used.`, `「${column}」列は使用されません。`],
    extra_cells: [`${rows} with more cells than there are column names.`, `列名より多くのセルがある行：${c}行`],
    empty_value: [`“${column}” is empty in ${rows}.`, `「${column}」が空の行：${c}行`],
    too_long: [`“${column}” is longer than 300 characters in ${rows}.`, `「${column}」が300文字を超える行：${c}行`],
    duplicate_sample: [`${rows} repeating a sample_id. Each sample needs its own.`, `sample_idが重複している行：${c}行。試料ごとに異なるIDが必要です。`],
    bad_date: [`${rows} with a date that couldn't be read. Write dates like 2024-06-01 09:30.`, `日時を読み取れない行：${c}行。2024-06-01 09:30 のように書いてください。`],
    future_date: [`${rows} with a date in the future.`, `未来の日付の行：${c}行`],
    needs_time_zone: logger ? ["Choose the time zone of the recorded times.", "記録時刻のタイムゾーンを選んでください。"] : problem.file === "profiles" ? ["Choose the time zone of the cast times.", "観測時刻のタイムゾーンを選んでください。"] : ["Choose the time zone of the collection times.", "採水時刻のタイムゾーンを選んでください。"],
    coordinates_not_numbers: [`${rows} where latitude or longitude isn't a plain number. Write 38.31, with a decimal point and without ° or N, or leave both empty.`, `緯度または経度が数値ではない行：${c}行。38.31 のように小数点を使い、°やNを付けずに書くか、両方とも空にしてください。`],
    semicolons: ["The columns are separated by semicolons. Save the file with commas or tabs between columns, and a decimal point in numbers.", "列がセミコロンで区切られています。列の区切りをカンマまたはタブにし、数値には小数点（ピリオド）を使って保存してください。"],
    maybe_not_species: [column === "…" ? `${c} more columns read as species don't look like species names.` : `“${column}” was read as a species. If it isn't one, untick it under “Columns”. If the dataset is saved, add the file again first.`, column === "…" ? `ほかにも、種名には見えない列が${c}列あります。` : `「${column}」列を種として読み取りました。種でない場合は、「列の対応」でチェックを外してください。保存済みの場合は、先にファイルを追加し直してください。`],
    not_species: [`${n(count, "1 column was", "# columns were")} left out, as you said ${count === 1 ? "it isn't" : "they aren't"} species.`, `種ではないと指定した列を除外しました：${c}列`],
    no_species_left: ["No column of species is left. Tick at least one under “Columns”.", "種の列が残っていません。「列の対応」で1つ以上選択してください。"],
    unit_line: ["The line below the column names was read as their units.", "列名のすぐ下の行を、単位として読み取りました。"],
    above_surface: [`${rows} up to 0.3 m above the surface (a small negative depth), read as 0 m. If they were measured in the air, delete them from your file.`, `水深がわずかに負の値（海面上0.3 m以内）のため、0 mとして読み取った行：${c}行。空気中で測定した行は、ファイルから削除してください。`],
    zone_in_times: problem.file === "samples" ? [`The times state their own time zone (${problem.to}) and are read in it. Days and months are counted in UTC, so a sample can count on the day before or after.`, `時刻に記載されたタイムゾーン（${problem.to}）で読み取りました。日付と月はUTCで数えるため、前日または翌日になる場合があります。`]
      : [`The times state their own time zone (${problem.to}). Days are counted in it.`, `時刻に記載されたタイムゾーン（${problem.to}）で読み取り、日付もそのタイムゾーンで数えます。`],
    station_like_time: [`The stations taken from the cast IDs look like times of day. If they are, choose “Not in this file” for the station and add a station column to the file.`, "キャストIDから読み取った観測点が、時刻のように見えます。時刻の場合は、観測点を「このファイルにはない」にし、ファイルに観測点の列を加えてください。"],
    cast_over_midnight: [`${n(count, "1 station has", "# times a station has")} readings just before and just after midnight, counted as two casts. If they are one cast, add a cast_id column.`, `真夜中の直前と直後に記録があり、2回の観測として数えた箇所：${c}か所。1回の観測の場合は、cast_id列を加えてください。`],
    maybe_fahrenheit: [`“${column}” may mean °F, but °C is chosen. Check the unit.`, `「${column}」は°Fを意味する可能性がありますが、°Cが選ばれています。単位を確認してください。`],
    few_dates_settle: [`Dates were read as ${problem.to} only because ${n(count, "1 date doesn't", "# dates don't")} fit the other order. If ${count === 1 ? "that date is" : "those dates are"} mistyped, correct your file. You are then asked for the order.`, `${c}件の日付がもう一方の順序に合わないため、「${ORDERS_JA[problem.to ?? ""] ?? problem.to}」の順で読み取りました。その日付が誤記の場合は、ファイルを修正してください。修正後に順序を選べます。`],
    two_depths: [`There is more than one depth column. “${column}” is used as the depth of each reading. If that's wrong, remove the other one and try again.`, `水深の列が複数あります。「${column}」を各測定値の水深として使用します。誤りの場合は、不要な列を削除してやり直してください。`],
    bad_coordinates: [`${rows} with coordinates that aren't valid. Latitude and longitude may be swapped.`, `座標が正しくない行：${c}行。緯度と経度が逆の可能性があります。`],
    needs_unit: [`Choose the unit of “${column}”.`, `「${column}」の単位を選んでください。`],
    which_temperature: [`This file has ${count} temperature columns: ${problem.to}. Choose the one with the water temperature under Columns.`, `このファイルには温度の列が${count}つあります：${problem.to}。「列の対応」で水温の列を選んでください。`],
    unit_may_be_wrong: [`Most values of “${column}” are unusual for the sea in ${problem.to}. Check the unit.`, `「${column}」の値の多くは、${problem.to}の海水温としては不自然です。単位を確認してください。`],
    unknown_unit: [`The unit in “${column}” isn't one OCEAN knows, so this column isn't used.`, `「${column}」の単位に対応していないため、この列は使用されません。`],
    no_measurements: ["No column holds a measurement OCEAN knows, such as temperature_c or salinity_psu.", "temperature_c や salinity_psu など、OCEANが対応する測定項目の列がありません。"],
    empty_column: [`The column “${column}” has no values.`, `「${column}」列に値がありません。`],
    negative_depth: [`${rows} with a negative depth. Write depths below the surface as positive numbers, and remove rows measured in the air.`, `水深が負の値の行：${c}行。海面からの深さを正の数で書き、空気中で測定した行は削除してください。`],
    too_deep: [`${rows} with a depth the sea doesn't have: over 11,000 m, or a marker for missing data such as 9999.`, `海ではありえない水深（11,000 m超、または9999などの欠測値）の行：${c}行`],
    maybe_no_value: [`“${column}” is exactly 999 in ${rows}. If that marks missing data, leave the cell empty.`, `「${column}」がちょうど999の行：${c}行。欠測を示す値の場合は、セルを空にしてください。`],
    impossible_value: logger ? [`“${column}” has ${n(count, "1 value", "# values")} the sea can't have: below -3 or above 45 °C, or a marker for missing data. Left out.`, `「${column}」に海ではありえない値（-3 °C未満、45 °C超、または欠測を示す値）が${c}件あります。使用しません。`] : [`“${column}” has ${n(count, "1 value", "# values")} the sea can't have, such as a marker for missing data. Left out of the charts.`, `「${column}」に海ではありえない値が${c}件あります（欠測を示す値など）。グラフには表示しません。`],
    unit_does_not_fit: [`Most values of “${column}” are impossible in its unit. Check the unit and the column.`, `「${column}」の値の多くが、この単位ではありえない値です。単位と列を確認してください。`],
    cast_two_stations: [`${rows} where one cast_id is at two stations. Each cast needs its own cast_id.`, `同じcast_idが2つの観測点にある行：${c}行。観測ごとに異なるcast_idが必要です。`],
    cast_two_dates: [`${rows} where one cast_id is on different days. Each cast needs its own cast_id.`, `同じcast_idが異なる日にある行：${c}行。観測ごとに異なるcast_idが必要です。`],
    duplicate_depth: [`${rows} repeating a depth of the same cast. All are kept. If two casts share a cast_id, give each its own.`, `同じ観測で水深が重複している行：${c}行。すべて残します。2回の観測が同じcast_idの場合は、それぞれ別のIDにしてください。`],
    far_from_site: logger ? [`${rows} more than 50 km from the site's other coordinates. Check the coordinates and the site name.`, `同じ地点のほかの座標から50 km以上離れている行：${c}行。座標と地点名を確認してください。`] : problem.file === "profiles" ? [`${rows} more than 50 km from the station's other casts. Check the coordinates and the station name.`, `同じ観測点のほかの観測から50 km以上離れている行：${c}行。座標と観測点名を確認してください。`] : [`${rows} more than 50 km from the other samples of the same site. Check the coordinates and the site name.`, `同じ地点のほかの試料から50 km以上離れている行：${c}行。座標と地点名を確認してください。`],
    bad_number: [`“${column}” isn't a number in ${rows}.`, `「${column}」が数値ではない行：${c}行`],
    bad_flag: [`${rows} where is_control isn't yes or no.`, `is_controlが yes / no ではない行：${c}行`],
    unknown_sample: [`${rows} with a sample_id that isn't in the samples file.`, `試料ファイルにないsample_idの行：${c}行`],
    bad_reads: [`${rows} where reads isn't a whole number of 0 or more.`, `readsが0以上の整数ではない行：${c}行`],
    duplicate_detection: [`${rows} repeating the same sample and species. Remove repeated rows. If they are different sequence variants, add an asv_id column with a different ID for each: their reads are then added together.`,
      `同じ試料と種の組み合わせが重複している行：${c}行。重複した行は削除してください。異なる配列バリアントの場合は、asv_id列を加えてそれぞれ異なるIDを記入すると、リード数を合計します。`],
    no_empty_samples: ["Every sample has a detection. If some samples had none, add them to the samples file: leaving them out makes every species look more common than it is.",
      "すべての試料で検出があります。検出がなかった試料がある場合は、試料ファイルに加えてください。含めないと、どの種も実際より多く見えてしまいます。"],
    unknown_sample_column: [column === "…" ? `${c} more columns of numbers don't match any sample_id in the samples file.` : `The column “${column}” holds numbers but isn't a sample_id in the samples file. Add the sample there, or remove the column.`,
      column === "…" ? `ほかにも、試料ファイルのsample_idと一致しない数値の列が${c}列あります。` : `「${column}」列には数値がありますが、試料ファイルのsample_idと一致しません。試料を追加するか、列を削除してください。`],
    no_sample_columns: ["No column matches a sample_id in the samples file. The names must be written the same way in both files.", "試料ファイルのsample_idと一致する列がありません。両方のファイルで同じ表記にしてください。"],
    not_reads: [`${rows} with an amount that isn't a number of reads. Only read counts can be used.`, `リード数ではない量の行：${c}行。使用できるのはリード数だけです。`],
    unnamed_rows: [`${n(count, "1 row or column", "# rows or columns")} without a species or group name, such as “Unassigned”. Left out.`, `種名や分類群名がない行または列（「Unassigned」など）：${c}件。除外しました。`],
    maybe_control: [`${n(count, "1 sample looks", "# samples look")} like a blank or control but ${count === 1 ? "isn't" : "aren't"} marked as one. If so, add an is_control column with “yes”: otherwise ${count === 1 ? "it counts" : "they count"} as ${count === 1 ? "a water sample" : "water samples"}.`,
      `ブランクや対照のように見えますが、そう記載されていない試料：${c}件。対照の場合は、is_control列に「yes」と記入してください。記入しないと、通常の試料として数えます。`],
    sample_not_covered: [`${n(count, "1 sample has", "# samples have")} no column or row in the detections file, so ${count === 1 ? "it counts" : "they count"} as having no detections. Check that this is right.`, `検出ファイルに列または行がない試料：${c}件。検出なしとして数えます。正しいか確認してください。`],
    no_temperature: [`${rows} without a temperature. Left out.`, `水温がない行：${c}行。使用しません。`],
    event_rows: [`${rows} that only note an event of the logger, such as “Stopped”. Left out.`, `ロガーの動作（「Stopped」など）だけを記録した行：${c}行。使用しません。`],
    site_for_all: [`Every reading is counted at the site you named: ${problem.to}.`, `すべての記録を、入力した地点「${problem.to}」のものとします。`],
    logger_from_name: [`The logger's serial number, ${problem.to}, was taken from the column name.`, `ロガーのシリアル番号（${problem.to}）を列名から読み取りました。`],
    converted_fahrenheit: ["Temperatures were converted from °F to °C. Your file isn't changed.", "水温を°Fから°Cに換算しました。ファイルは変更されません。"],
    zone_from_name: [`Times are read in the time zone the column name states: ${problem.to}. The time zone you choose only decides where a day begins.`, `時刻を、列名に記載されたタイムゾーン（${problem.to}）で読み取りました。選んだタイムゾーンは、日付の区切りにのみ使用します。`],
    dates_read_as: orders.length > 1 ? [`Dates were read in different orders for different loggers: ${orders.join(" and ")}. Check the first and last date of each.`, `日付の順序はロガーごとに異なります（${orders.map(o => ORDERS_JA[o] ?? o).join("と")}）。各ロガーの最初と最後の日付を確認してください。`]
      : [`Dates were read as ${problem.to}. Check the first and last date.`, `日付を「${ORDERS_JA[problem.to ?? ""] ?? problem.to}」の順で読み取りました。最初と最後の日付を確認してください。`],
    date_order: ["The dates of a logger can be read in more than one order of day, month and year. Choose the order below.", "日付の年・月・日の順序が2通り以上に読み取れるロガーがあります。下で順序を選んでください。"],
    remark_like_row: ["A remark over several lines has as many commas as the table. If it holds a row of the table, a quotation mark is missing: correct your file, or that row isn't counted.", "複数行にわたる備考に、表と同じ数以上のコンマがあります。表の行が含まれている場合は引用符が欠けており、その行は集計されません。ファイルを修正してください。"],
    another_zone: [`“${column}” also names another time zone. The times were read in ${problem.to}. If that is wrong, change the column's name in your file.`, `「${column}」には別のタイムゾーンも書かれています。時刻は${problem.to}として読み取りました。誤りの場合は、ファイルの列名を変更してください。`],
    column_left_out: [`“${column}” isn't used, because it holds text or values that don't fit its unit. Correct them in your file to use the column.`, `「${column}」には文字、または単位に合わない値があるため、使用しません。使用するにはファイルを修正してください。`],
    zone_unclear: [`“${column}” may state a time zone that OCEAN can't read for certain. The time zone you choose is used.`, `「${column}」にはタイムゾーンが書かれている可能性がありますが、確実には読み取れません。選んだタイムゾーンを使用します。`],
    depths_joined: ["Readings at different depths of a site were taken as one logger. If they are from different loggers, add a logger_id column.", "同じ地点の異なる水深の記録を、1台のロガーのものとしました。別のロガーの記録の場合は、logger_id列を加えてください。"],
    depths_unclear: ["Readings at a site are from depths more than 5 m apart, and it isn't clear which logger each belongs to. Add a logger_id column.", "同じ地点に水深の差が5 mを超える記録があり、どのロガーのものか判断できません。logger_id列を加えてください。"],
    read_as_midnight: [`${rows} with a date only, read as 00:00 like Excel writes it.`, `日付のみのため、Excelの表記にならい00:00として読み取った行：${c}行`],
    duplicate_time: [`${rows} repeating a time of the same logger. All are kept. If they are from different loggers, add a logger_id column.`, `同じロガーで日時が重複している行：${c}行。すべて残します。別のロガーの記録の場合は、logger_id列を加えてください。`],
    time_gap: [`${n(count, "1 gap", "# gaps")} in the records, much longer than the usual time between readings.`, `記録の途切れ：${c}か所。通常の記録間隔より大幅に長い空白です。`],
    out_of_water: [`${n(count, "1 sudden change", "# sudden changes")} near the start or end of a record. The logger may have been out of the water. Nothing is removed: if so, delete those rows from your file.`, `記録の開始または終了付近での急な水温の変化：${c}か所。ロガーが水中になかった可能性があります。自動では削除しません。該当する場合は、ファイルからその行を削除してください。`],
    too_many_loggers: [`This file has more than ${c} loggers. Check that the right columns are read as the site and the logger, or split the file.`, `ロガーが${c}台を超えています。地点とロガーの列が正しいか確認するか、ファイルを分けてください。`],
    header_block: ["The table starts below a block of lines from the instrument. Delete the lines above the column names. If the table has no column names, add a line with them.", "表の上に機器の情報の行があります。列名より上の行を削除してください。列名がない場合は、列名の行を加えてください。"],
    unit_row: ["The line below the column names holds only units. Delete this line.", "列名の下の行が単位だけです。この行を削除してください。"],
    absent_rows: [`${rows} marked “absent” counted as not detected.`, `「absent」と記された行を不検出として集計しました：${c}行`],
    title_row: ["Text above the column names was skipped.", "列名より上の行は読み飛ばしました。"],
    total_row: ["Rows of totals were left out.", "合計の行は除外しました。"],
    read_as: [`“${column}” was read as ${to}.`, `「${column}」を${to}として読み取りました。`],
    read_as_control: [`${n(count, "1 sample was read as a control", "# samples were read as controls")} from the sample type.`, `試料の種類から対照として読み取った試料：${c}件`],
    read_as_water: [`${n(count, "1 sample was", "# samples were")} read as water samples, not controls, from the sample type: ${to}.`, `試料の種類から、対照ではなく通常の試料として読み取った試料：${c}件（${to}）`],
    wide_table: [`Read as a table with one column per sample (${c}).`, `試料ごとに1列の表として読み取りました（${c}列）。`],
    matrix_table: [`Read as a table with one column per species (${c}).`, `種ごとに1列の表として読み取りました（${c}列）。`],
    combined_rows: [`Rows with the same name were added together for ${n(count, "1 name", "# names")}.`, `同じ名前の行を合計しました：${c}件`],
  };
  const found = text[code] ?? ["Something in this file needs a look.", "このファイルに確認が必要な点があります。"];
  return found[locale === "en" ? 0 : 1];
}
export function examplesText(problem: Problem, locale: Locale): string {
  if (!problem.examples.length) return "";
  const list = problem.examples.map(e => e.value ? `${e.row} (${e.value})` : String(e.row)).join(", ");
  const more = problem.count > problem.examples.length;
  return say(locale, `${problem.examples.length === 1 && !more ? "Row" : "Rows"} ${list}${more ? "…" : ""}`, `行 ${list}${more ? "…" : ""}`);
}
export function failureText(reason: Failure, locale: Locale): string {
  const text: Record<Failure, [string, string]> = {
    access: ["You no longer have access to this page.", "このページを利用できなくなりました。"],
    missing: ["This dataset no longer exists.", "このデータセットは存在しません。"],
    too_large: ["This file is larger than 10 MB. Split it into smaller datasets.", "ファイルが10 MBを超えています。複数のデータセットに分けてください。"],
    storage_full: ["There isn't enough space left. Delete a dataset you don't need.", "空き容量が足りません。不要なデータセットを削除してください。"],
    too_many_datasets: ["You've reached the number of datasets you can keep. Delete one first.", "保存できるデータセット数の上限です。先に1つ削除してください。"],
    empty_file: ["This file is empty.", "ファイルが空です。"],
    has_problems: ["Fix the problems in the files first.", "先にファイルの問題を修正してください。"],
    anemone_unreadable: ["A file in this folder couldn't be read. It may be cut off or changed. Download the folder again.", "フォルダ内のファイルを読み取れません。途中で切れているか、変更されている可能性があります。もう一度ダウンロードしてください。"],
    anemone_too_large: ["This folder holds too many samples for one dataset. Choose a folder with fewer, such as one run.", "1つのデータセットには試料が多すぎます。1回のラン（RUN）など、より小さいフォルダを選んでください。"],
    anemone_no_samples: ["No ANEMONE samples were found in this folder. Each sample's folder needs its sample.tsv.xz file.", "このフォルダにANEMONEの試料が見つかりません。試料ごとのフォルダにsample.tsv.xzが必要です。"],
    anemone_no_species: ["This folder has no species files. Each sample's folder needs its community_qc3nn_target.tsv.xz file.", "このフォルダに種のファイルがありません。試料ごとのフォルダにcommunity_qc3nn_target.tsv.xzが必要です。"],
    too_many_lookups: ["This dataset has too many places and days to look up: the limit is 1,000, and 5,000 samples.", "地点と日付の組み合わせが多すぎます。上限は1,000件、試料は5,000件です。"],
    satellite_unavailable: ["The satellite data server isn't answering right now, so the temperatures can't be looked up. This is on its side, and your dataset is fine. Anything already found is kept. Try another source, or the same one again in a few hours.", "現在、衛星データのサーバーから応答がなく、海面水温を取得できません。サーバー側の問題であり、データセットに問題はありません。取得済みの値は保存されています。別のデータ元を選ぶか、数時間後にもう一度お試しください。"],
    too_many_choices: ["Too many columns were left out. Remove some of them from your file instead.", "除外した列が多すぎます。不要な列はファイルから削除してください。"],
    files_replaced: ["This dataset's files were replaced in another tab. Reload this page to see them.", "別のタブでファイルが差し替えられました。ページを再読み込みしてください。"],
    files_changed: ["These files were changed in another tab after this check, so nothing was saved. Reload this page to see the check of the files as they are now.", "この確認の後に、別のタブでファイルが変更されたため、保存していません。ページを再読み込みして、現在のファイルの確認結果をご覧ください。"],
    changed_elsewhere: ["This dataset was changed in another tab. Reload this page and try again.", "このデータセットは別のタブで変更されました。ページを再読み込みして、もう一度お試しください。"],
    invalid_names: ["This choice couldn't be saved. Reload this page and try again.", "選択を保存できませんでした。ページを再読み込みして、もう一度お試しください。"],
    busy: ["Too many requests. Wait a minute and try again.", "リクエストが多すぎます。1分ほど待ってからお試しください。"],
    unavailable: ["That didn't work. Check your connection and try again.", "処理できませんでした。接続を確認して、もう一度お試しください。"],
  };
  return text[reason][locale === "en" ? 0 : 1];
}
