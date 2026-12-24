/** The combined catalogue summary: every sealed collection in one plain overview. */
import type { Locale } from "./model";
import { SITE_ID, TAXON_NAME } from "./edna-model.ts";
import { ctdMode, type CtdMode } from "./ctd-model.ts";

export type Text = { en: string; ja: string };
export type Family = "edna_metabarcoding" | "remote_sensing" | "ctd" | "metagenome";
export type Period = { start: string; end: string };
export type SummaryDataset = {
  snapshot_id: string; id: string; family: Family; title: Text; collection: Text | null; project: string | null;
  tables: Record<string, number | null>; period: Period | null; months: [string, number][];
  review: string | null; availability: string | null;
  samples?: { total: number; controls: number };
  /** eDNA provider sequencing runs in this dataset; these tell a project's datasets apart. */
  runs?: string[];
  /** eDNA field-sample sites of this dataset alone: [lat, lon, samples]. */
  sites?: [number, number, number][];
  area?: { south: number; north: number; west: number; east: number }; missing_days?: number | null;
};
export type CatalogueSummary = {
  schema_version: "ocean-catalogue-summary-v1"; access_revision: string;
  snapshots: { snapshot_id: string; label: Text | null }[];
  datasets: SummaryDataset[];
  /** eDNA field-sample sites rounded to 0.01°: [lat, lon, project, samples]. */
  sites: [number, number, string | null, number][];
};
export type SummaryState = { status: "building"; retryAfter: number } | { status: "ready"; summary: CatalogueSummary };

export const FAMILIES: Family[] = ["edna_metabarcoding", "remote_sensing", "ctd", "metagenome"];
const say = (locale: Locale, en: string, ja: string) => locale === "en" ? en : ja;

export function familyName(family: Family, locale: Locale): string {
  return { edna_metabarcoding: say(locale, "eDNA", "環境DNA"), remote_sensing: say(locale, "Sea temperature", "海面水温"),
    ctd: say(locale, "CTD", "CTD"), metagenome: say(locale, "Metagenome", "メタゲノム") }[family];
}
export function familyDescription(family: Family, locale: Locale): string {
  return {
    edna_metabarcoding: say(locale, "Fish DNA found in seawater samples (ANEMONE, MiFish)", "海水サンプルから検出された魚類のDNA（ANEMONE・MiFish）"),
    remote_sensing: say(locale, "Daily satellite sea-surface temperature (MUR) for an area off Miyagi", "宮城沖の一区画の日別衛星海面水温（MUR）"),
    ctd: say(locale, "Water temperature, salinity and depth profiles from CTD casts in Onagawa Bay", "女川湾のCTD観測による水温・塩分・深度のプロファイル"),
    metagenome: say(locale, "Sequencing libraries and taxon matrices from seawater samples", "海水サンプルのシーケンスライブラリと分類群の行列"),
  }[family];
}

const isText = (v: any): v is Text => v !== null && typeof v === "object" && typeof v.en === "string" && typeof v.ja === "string";
const isCount = (v: unknown): v is number => typeof v === "number" && Number.isSafeInteger(v) && v >= 0;
const isMonth = (v: unknown) => typeof v === "string" && /^\d{4}-\d{2}$/.test(v);
const isDate = (v: unknown) => typeof v === "string" && /^\d{4}-\d{2}(-\d{2})?$/.test(v);
const isNumber = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

function dataset(v: any): v is SummaryDataset {
  return v !== null && typeof v === "object" && typeof v.snapshot_id === "string" && typeof v.id === "string"
    && FAMILIES.includes(v.family) && isText(v.title) && (v.collection === null || isText(v.collection))
    && (v.project === null || typeof v.project === "string")
    && v.tables !== null && typeof v.tables === "object" && Object.values(v.tables).every((n) => n === null || isCount(n))
    && (v.period === null || (isDate(v.period?.start) && isDate(v.period?.end)))
    && Array.isArray(v.months) && v.months.every((m: any) => Array.isArray(m) && m.length === 2 && isMonth(m[0]) && isCount(m[1]))
    && (v.review === null || typeof v.review === "string") && (v.availability === null || typeof v.availability === "string")
    && (v.samples === undefined || (isCount(v.samples?.total) && isCount(v.samples?.controls)))
    && (v.runs === undefined || (Array.isArray(v.runs) && v.runs.every((r: unknown) => typeof r === "string")))
    && (v.sites === undefined || (Array.isArray(v.sites) && v.sites.every((s: any) => Array.isArray(s) && s.length === 3 && isNumber(s[0]) && isNumber(s[1]) && Math.abs(s[0]) <= 90 && Math.abs(s[1]) <= 180 && isCount(s[2]))))
    && (v.area === undefined || ["south", "north", "west", "east"].every((k) => isNumber(v.area?.[k])))
    && (v.missing_days === undefined || v.missing_days === null || isCount(v.missing_days));
}

/** Accepts the summary or the "still building" reply; anything else is refused. */
export function parseSummary(value: any): SummaryState | null {
  if (value?.status === "building") return { status: "building", retryAfter: isCount(value.retry_after) ? Math.min(Math.max(value.retry_after, 3), 60) : 10 };
  if (value?.schema_version !== "ocean-catalogue-summary-v1" || typeof value.access_revision !== "string") return null;
  if (!Array.isArray(value.snapshots) || !value.snapshots.every((s: any) => typeof s?.snapshot_id === "string" && (s.label === null || isText(s.label)))) return null;
  if (!Array.isArray(value.datasets) || !value.datasets.every(dataset)) return null;
  if (!Array.isArray(value.sites) || !value.sites.every((s: any) => Array.isArray(s) && s.length === 4 && isNumber(s[0]) && isNumber(s[1])
    && Math.abs(s[0]) <= 90 && Math.abs(s[1]) <= 180 && (s[2] === null || typeof s[2] === "string") && isCount(s[3]))) return null;
  return { status: "ready", summary: value as CatalogueSummary };
}

export type ProjectGroup = { project: string; datasets: SummaryDataset[]; period: Period | null; samples: number; controls: number; sites: number };
export type FamilyGroup = { family: Family; datasets: SummaryDataset[]; period: Period | null; projects: ProjectGroup[] };

export function spanOf(periods: (Period | null)[]): Period | null {
  const known = periods.filter((p): p is Period => p !== null);
  if (!known.length) return null;
  return { start: known.map((p) => p.start).sort()[0], end: known.map((p) => p.end).sort().at(-1)! };
}

/** Groups by source, then (for eDNA) by provider project, in a stable order. */
export function groupSummary(summary: CatalogueSummary, datasets = summary.datasets): FamilyGroup[] {
  return FAMILIES.flatMap((family) => {
    const members = datasets.filter((d) => d.family === family);
    if (!members.length) return [];
    const projects = new Map<string, SummaryDataset[]>();
    if (family === "edna_metabarcoding") for (const d of members) projects.set(d.project ?? "", [...(projects.get(d.project ?? "") ?? []), d]);
    return [{ family, datasets: members, period: spanOf(members.map((d) => d.period)),
      projects: [...projects].sort(([a], [b]) => a.localeCompare(b)).map(([project, list]) => ({
        project, datasets: [...list].sort((a, b) => (a.period?.start ?? "9999").localeCompare(b.period?.start ?? "9999") || a.id.localeCompare(b.id)), period: spanOf(list.map((d) => d.period)),
        samples: list.reduce((n, d) => n + (d.samples?.total ?? 0), 0), controls: list.reduce((n, d) => n + (d.samples?.controls ?? 0), 0),
        sites: summary.sites.filter((s) => s[2] === project).length })) }];
  });
}

export function matchesSearch(d: SummaryDataset, text: string): boolean {
  const q = text.trim().toLowerCase();
  if (!q) return true;
  return [d.title.en, d.title.ja, d.project ?? "", ...(d.runs ?? []), d.collection?.en ?? "", d.collection?.ja ?? "", d.id, familyName(d.family, "en"), familyName(d.family, "ja")]
    .some((s) => s.toLowerCase().includes(q));
}

const MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export function formatPoint(value: string, locale: Locale): string {
  const [y, m, d] = value.split("-");
  if (!m) return y;
  if (locale === "ja") return d ? `${y}年${Number(m)}月${Number(d)}日` : `${y}年${Number(m)}月`;
  return d ? `${Number(d)} ${MONTHS_EN[Number(m) - 1]} ${y}` : `${MONTHS_EN[Number(m) - 1]} ${y}`;
}
export function formatPeriod(period: Period | null, locale: Locale): string {
  if (!period) return say(locale, "Dates not recorded", "日付の記録なし");
  const a = formatPoint(period.start, locale), b = formatPoint(period.end, locale);
  return a === b ? a : `${a} – ${b}`;
}
/** Decimal year for placing a date on the timeline (month or day precision). */
export function yearValue(value: string, end = false): number {
  const [y, m, d] = value.split("-").map(Number);
  if (!m) return y + (end ? 1 : 0);
  if (!d) return y + (m - (end ? 0 : 1)) / 12;
  return y + (m - 1) / 12 + (d - (end ? 0 : 1)) / 365;
}

const n = (value: number, locale: Locale) => value.toLocaleString(locale === "en" ? "en-US" : "ja-JP");
/** What the records are, in words: "162 casts · 10,955 depth readings". */
export function recordSummary(d: SummaryDataset, locale: Locale): string {
  const t = d.tables;
  if (d.family === "edna_metabarcoding" && d.samples) {
    const field = d.samples.total - d.samples.controls;
    return say(locale, `${n(field, locale)} samples` + (d.samples.controls ? ` + ${n(d.samples.controls, locale)} controls` : ""),
      `${n(field, locale)} サンプル` + (d.samples.controls ? ` ＋対照 ${n(d.samples.controls, locale)}` : ""));
  }
  if (d.family === "ctd") return [t.casts != null && say(locale, `${n(t.casts, locale)} casts`, `${n(t.casts, locale)} キャスト`),
    t.depth_observations != null && say(locale, `${n(t.depth_observations, locale)} depth readings`, `深度ごとの測定 ${n(t.depth_observations, locale)}`)].filter(Boolean).join(" · ");
  if (d.family === "metagenome") return [t.collections != null && say(locale, `${n(t.collections, locale)} samples`, `${n(t.collections, locale)} サンプル`),
    t.run_qc != null && say(locale, `${n(t.run_qc, locale)} sequencing runs`, `シーケンス実行 ${n(t.run_qc, locale)}`)].filter(Boolean).join(" · ");
  if (d.family === "remote_sensing" && t.observations != null) return say(locale, `${n(t.observations, locale)} daily values`, `日別の値 ${n(t.observations, locale)}`)
    + (d.missing_days ? say(locale, ` (${n(d.missing_days, locale)} days missing)`, `（欠測 ${n(d.missing_days, locale)} 日）`) : "");
  const total = Object.values(t).reduce<number>((a, b) => a + (b ?? 0), 0);
  return say(locale, `${n(total, locale)} records`, `${n(total, locale)} 件`);
}

/** The row name: an eDNA dataset is named by its sequencing run(s), since every one in a project shares a title. */
export function datasetName(d: SummaryDataset, locale: Locale): string {
  if (d.family !== "edna_metabarcoding" || !d.runs?.length) return d.title[locale];
  const runs = d.runs.length > 3 ? `${d.runs.slice(0, 3).join(", ")} …` : d.runs.join(", ");
  return say(locale, `Sequencing run ${runs}`, `シーケンス実行 ${runs}`).replace("run ", d.runs.length > 1 ? "runs " : "run ");
}

/** Row names within one list, with the period added wherever two rows would otherwise read the same. */
export function distinctNames(datasets: SummaryDataset[], locale: Locale): Map<string, string> {
  const names = new Map(datasets.map((d) => [d.id, datasetName(d, locale)]));
  const seen = new Map<string, number>();
  for (const name of names.values()) seen.set(name, (seen.get(name) ?? 0) + 1);
  for (const d of datasets) if (seen.get(names.get(d.id)!)! > 1) names.set(d.id, `${names.get(d.id)} · ${formatPeriod(d.period, locale)}`);
  return names;
}

/** Catalogue address of one dataset's plain page. */
export function datasetUrl(d: Pick<SummaryDataset, "snapshot_id" | "id">): string {
  return `/?${new URLSearchParams({ view: "catalogue", dataset: d.id, snapshot: d.snapshot_id }).toString()}`;
}
/** The detailed (tree) browser opened on one dataset. */
export function technicalUrl(d: Pick<SummaryDataset, "snapshot_id" | "id">, section?: string): string {
  const query = new URLSearchParams({ view: "catalogue", snapshot: d.snapshot_id, node: d.id });
  if (section) query.set("section", section);
  return `/?${query.toString()}`;
}
export type CatalogueMode = { kind: "home" } | { kind: "dataset"; id: string; snapshotId: string | null } | { kind: "browser" }
  | CtdMode
  | { kind: "sites" } | { kind: "site"; id: string } | { kind: "taxa" } | { kind: "taxon"; name: string }
  | { kind: "compare"; of: "sites" | "taxa"; a: string | null; b: string | null };
/** Which catalogue page an address shows: the overview, a dataset page, or the detailed browser. */
export function catalogueMode(search: string): CatalogueMode {
  const query = new URLSearchParams(search);
  const dataset = query.get("dataset");
  const site = query.get("site"), taxon = query.get("taxon");
  const compare = query.get("compare");
  if (compare === "sites" || compare === "taxa") {
    const name = (key: string) => { const v = query.get(key); return v && (compare === "sites" ? SITE_ID : TAXON_NAME).test(v) ? v : null; };
    return { kind: "compare", of: compare, a: name("a"), b: name("b") };
  }
  const ctd = ctdMode(query);
  if (ctd) return ctd;
  if (site && SITE_ID.test(site)) return { kind: "site", id: site };
  if (taxon && TAXON_NAME.test(taxon)) return { kind: "taxon", name: taxon };
  if (query.get("sites") === "1") return { kind: "sites" };
  if (query.get("taxa") === "1") return { kind: "taxa" };
  if (dataset && /^[A-Za-z0-9][A-Za-z0-9._:-]{0,255}$/.test(dataset)) return { kind: "dataset", id: dataset, snapshotId: query.get("snapshot") };
  const browserKeys = ["snapshot", "node", "parent", "search", "roots", "sources", "kinds", "authorities", "cursor", "section", "limit", "source", "tree"];
  return browserKeys.some((key) => query.has(key)) ? { kind: "browser" } : { kind: "home" };
}
