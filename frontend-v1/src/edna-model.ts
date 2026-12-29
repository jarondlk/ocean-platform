/** eDNA site and taxon pages and data release notes: response shapes, light validation and formatting. */
import type { Locale } from "./model.ts";

export type EdnaSource = { name: string; url: string | null; id?: string };
export type EdnaCoverage = { samples: number; sites: number; taxa: number; first: string | null; last: string | null };
export type EdnaSiteRow = { id: string; name: string; codes: string[]; projects: string[]; lat: number | null; lon: number | null;
  samples: number; taxa: number; first: string | null; last: string | null };
export type EdnaTaxonRow = { name: string; rank: string; class: string | null; order: string | null; family: string | null; genus: string | null;
  samples_detected: number; sites: number; first: string | null; last: string | null; share?: number | null };
export type ShareRow = { samples: number; detected: number; share: number | null };
/** Set on a site from the person's own dataset. `unmatched`: names there that aren't matched to OCEAN's. */
export type OwnSite = { dataset: string; name: string; unmatched: number; method: string; collectedBy: string };
/** One OCEAN taxon in one of the person's datasets. `sites` lists only those where it was detected. */
export type OwnTaxon = ShareRow & { dataset: string; dataset_name: string; method: string; collected_by: string; unmatched: number;
  by_month: (ShareRow & { month: number })[];
  sites: (ShareRow & { key: string; site: string; lat: number | null; lon: number | null; first: string; last: string })[] };
/** `by`: why a logger is shown at a site: it has the same site name, or lies near. `km` is null where one of the two has no coordinates. */
export type SiteLogger = { dataset: string; dataset_name: string; site: string; logger: string; depths: number[]; by: "name" | "distance"; km: number | null; days: { date: string; readings: number; mean: number; min: number; max: number }[] };
export type EdnaSitePage = EdnaSiteRow & {
  own?: OwnSite;
  samples_by_month: { month: string; samples: number }[];
  /** `own`: a name from the person's file that OCEAN doesn't have, or that isn't matched yet. */
  taxa_found: { own?: boolean; name: string; rank: string | null; family: string | null; samples_detected: number; share: number | null; first: string | null; last: string | null }[];
  taxa_listed: number;
  temperature: { date: string; water_temp_c: number | null; sst_c: number | null }[];
  /** Where the satellite temperatures of a person's own site are from. OCEAN's are always MUR's. */
  sst_source?: string | null;
  /** The person's own temperature loggers at this site of theirs, with the days sampled here. */
  loggers?: SiteLogger[]; loggers_not_shown?: number;
  limits: string[]; sources: EdnaSource[];
};
export type EdnaTaxonPage = EdnaTaxonRow & {
  samples_total: number; share: number | null;
  by_year: (ShareRow & { year: number })[]; by_month: (ShareRow & { month: number })[];
  sites_detected: (ShareRow & { id: string; name: string; lat: number | null; lon: number | null; first: string | null; last: string | null })[];
  limits: string[]; sources: EdnaSource[];
};
export type DataRelease = { id: string; dataset: string; kind: "initial" | "update"; released: string;
  totals: { samples: number; sites: number; taxa: number; first: string | null; last: string | null };
  added: { samples: number; sites: string[]; site_count: number; taxa: string[]; taxon_count: number; projects: string[]; first: string | null; last: string | null } };

const object = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null && !Array.isArray(value);
const count = (value: unknown) => typeof value === "number" && Number.isInteger(value) && value >= 0;

function invalid(): never { throw new Error("invalid eDNA response"); }

export function parseSites(raw: unknown): { coverage: EdnaCoverage; sites: EdnaSiteRow[] } {
  if (!object(raw) || !object(raw.coverage) || !Array.isArray(raw.sites)) invalid();
  for (const s of raw.sites as unknown[]) if (!object(s) || typeof s.id !== "string" || !count(s.samples)) invalid();
  return raw as never;
}
export function parseTaxa(raw: unknown): { coverage: EdnaCoverage; taxa: EdnaTaxonRow[] } {
  if (!object(raw) || !object(raw.coverage) || !Array.isArray(raw.taxa)) invalid();
  for (const t of raw.taxa as unknown[]) if (!object(t) || typeof t.name !== "string" || !count(t.samples_detected)) invalid();
  return raw as never;
}
export function parseSite(raw: unknown, id: string): EdnaSitePage {
  if (!object(raw) || raw.id !== id || !Array.isArray(raw.samples_by_month) || !Array.isArray(raw.taxa_found) || !Array.isArray(raw.temperature)) invalid();
  return raw as never;
}
export function parseTaxon(raw: unknown, name: string): EdnaTaxonPage {
  if (!object(raw) || raw.name !== name || !Array.isArray(raw.by_year) || !Array.isArray(raw.by_month) || !Array.isArray(raw.sites_detected)) invalid();
  return raw as never;
}
export function parseReleases(raw: unknown): DataRelease[] {
  if (!object(raw) || raw.schema_version !== "ocean-data-releases-v1" || !Array.isArray(raw.releases)) invalid();
  for (const r of raw.releases as unknown[]) if (!object(r) || typeof r.id !== "string" || typeof r.released !== "string" || !object(r.totals) || !object(r.added)) invalid();
  return raw.releases as DataRelease[];
}

/** A person's own sites as rings for the map of the site list. Those without coordinates are only in the list. */
export function ownSitePlaces(rows: readonly { dataset: string; dataset_name: string; key: string; site: string; samples: number; lat?: number | null; lon?: number | null }[], locale: Locale) {
  return rows.filter((s) => s.lat != null && s.lon != null).map((s) => ({ lat: s.lat!, lon: s.lon!, family: "edna_metabarcoding" as const, own: true, key: mySiteId(s.dataset, s.key),
    label: say(locale, `${s.site} (my data, ${s.dataset_name}): ${s.samples} ${s.samples === 1 ? "sample" : "samples"}`, `${s.site}（マイデータ、${s.dataset_name}）：${s.samples} 試料`) }));
}

export const say = (locale: Locale, en: string, ja: string) => locale === "en" ? en : ja;
const MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function percent(share: number | null | undefined, locale: Locale): string {
  if (share == null) return "—";
  const value = share * 100;
  const text = value > 0 && value < 1 ? "<1" : String(Math.round(value));
  return `${text}%`;
}
export function number(value: number, locale: Locale): string { return value.toLocaleString(locale === "en" ? "en-US" : "ja-JP"); }
export function monthName(month: number, locale: Locale): string { return locale === "en" ? MONTHS_EN[month - 1] : `${month}月`; }
export function formatDay(day: string | null, locale: Locale): string {
  if (!day) return "—";
  const [y, m, d] = day.split("-").map(Number);
  return locale === "en" ? `${d} ${MONTHS_EN[m - 1]} ${y}` : `${y}年${m}月${d}日`;
}
export function formatMonth(month: string, locale: Locale): string {
  const [y, m] = month.split("-").map(Number);
  return locale === "en" ? `${MONTHS_EN[m - 1]} ${y}` : `${y}年${m}月`;
}
export function span(first: string | null, last: string | null, locale: Locale): string {
  if (!first || !last) return "—";
  return first === last ? formatDay(first, locale) : `${formatDay(first, locale)} – ${formatDay(last, locale)}`;
}
/** What to write at the ends of a time axis: days within one month, months within about two years, otherwise years. One label for one time. */
export function axisEnds(first: number, last: number, locale: Locale): string[] {
  const [a, b] = [first, last].map((t) => new Date(t).toISOString().slice(0, 10));
  if (a === b) return [formatDay(a, locale)];
  if (a.slice(0, 7) === b.slice(0, 7)) return [formatDay(a, locale), formatDay(b, locale)];
  return last - first < 731 * 864e5 ? [formatMonth(a.slice(0, 7), locale), formatMonth(b.slice(0, 7), locale)] : [a.slice(0, 4), b.slice(0, 4)];
}
/** Decimals to show: seawater densities in g/cm³ differ only from the third one on. */
export const decimals = (unit: string | null | undefined, usual = 3) => unit === "g/cm³" ? 6 : usual;
export function rankLabel(rank: string, locale: Locale): string {
  const names: Record<string, [string, string]> = { species: ["Species", "種"], genus: ["Genus", "属"], family: ["Family", "科"], order: ["Order", "目"], class: ["Class", "綱"] };
  const [en, ja] = names[rank] ?? [rank, rank];
  return say(locale, en, ja);
}

/** Catalogue addresses for the eDNA pages. */
export const sitesUrl = () => "/?view=catalogue&sites=1";
export const taxaUrl = () => "/?view=catalogue&taxa=1";
export const siteUrl = (id: string) => `/?view=catalogue&site=${encodeURIComponent(id)}`;
export const taxonUrl = (name: string) => `/?view=catalogue&taxon=${encodeURIComponent(name)}`;
export const compareUrl = (of: "sites" | "taxa", a?: string | null, b?: string | null) =>
  `/?view=catalogue&compare=${of}${a ? `&a=${encodeURIComponent(a)}` : ""}${b ? `&b=${encodeURIComponent(b)}` : ""}`;
export const SITE_ID = /^[^\u0000-\u001f<>]{1,120}$/u;
export const TAXON_NAME = /^[^\u0000-\u001f<>]{1,160}$/u;

/** A site of the person's own data in an address: "my:", the dataset, and a key instead of the site's name, as addresses are logged. */
const MY_SITE = /^my:([0-9a-f]{32}):([0-9a-f]{16})$/;
export const mySiteId = (dataset: string, key: string) => `my:${dataset}:${key}`;
export function parseMySite(id: string): { dataset: string; key: string } | null {
  const found = MY_SITE.exec(id);
  return found && { dataset: found[1], key: found[2] };
}

/** Case- and space-insensitive search over names. */
export function matches(text: string, query: string): boolean {
  const q = query.trim().toLowerCase().replace(/\s+/g, " ");
  return !q || text.toLowerCase().includes(q);
}

/** Every month from the first to the last, so gaps in sampling stay visible. */
export function monthRange(rows: { month: string; samples: number }[]): { month: string; samples: number }[] {
  if (!rows.length) return [];
  const counts = new Map(rows.map((r) => [r.month, r.samples]));
  const out: { month: string; samples: number }[] = [];
  let [y, m] = rows[0].month.split("-").map(Number);
  const last = rows[rows.length - 1].month;
  for (;;) {
    const key = `${y}-${String(m).padStart(2, "0")}`;
    out.push({ month: key, samples: counts.get(key) ?? 0 });
    if (key >= last || out.length > 600) break;
    m === 12 ? (y++, m = 1) : m++;
  }
  return out;
}
