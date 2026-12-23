/** Two eDNA sites, or two taxa, side by side. Pure functions over the existing site and taxon pages; no model involved.
 *
 * Everything compares shares of samples, never raw detections, because sampling effort differs widely:
 * half of the sites have one or two samples. The cautions say when a comparison can't carry much weight.
 */
import type { EdnaSitePage, EdnaTaxonPage } from "./edna-model.ts";

export const FEW_SAMPLES = 10;
/** Below this share of samples taken in matching calendar months, season may explain a difference. */
export const SEASON_OVERLAP = 0.5;

export type Cell = { detected: number; samples: number; share: number | null };
/** `unknown`: a missing taxon can't be read as "not detected": the site's list was cut short, or OCEAN doesn't know the name. */
export type Group = "both" | "a" | "b" | "unknown";
export type CompareRow = { key: string; own?: boolean; rank: string | null; family: string | null; a: Cell | null; b: Cell | null; group: Group };
export type Pair = { key: string; a: Cell; b: Cell };

const cell = (detected: number, samples: number): Cell => ({ detected, samples, share: samples ? detected / samples : null });

function groupOf(a: Cell | null, b: Cell | null): Group {
  if (!a || !b) return "unknown";
  return a.detected && b.detected ? "both" : a.detected ? "a" : "b";
}
/** Largest difference in share first; rows that can't be compared come last. */
function ordered(rows: CompareRow[]): CompareRow[] {
  const gap = (r: CompareRow) => r.a?.share == null || r.b?.share == null ? -1 : Math.abs(r.a.share - r.b.share);
  return rows.sort((x, y) => gap(y) - gap(x) || x.key.localeCompare(y.key, "en"));
}
export function countGroups(rows: CompareRow[]): Record<Group, number> {
  const out: Record<Group, number> = { both: 0, a: 0, b: 0, unknown: 0 };
  for (const r of rows) out[r.group]++;
  return out;
}

/** True when the page lists fewer taxa than the site has. */
export const isCut = (page: EdnaSitePage) => page.taxa_found.length < page.taxa;

export function compareSiteTaxa(a: EdnaSitePage, b: EdnaSitePage): CompareRow[] {
  const inA = new Map(a.taxa_found.map((t) => [t.name, t])), inB = new Map(b.taxa_found.map((t) => [t.name, t]));
  // OCEAN may know the same fish by another name, so it can't be said to be missing there.
  const missing = (page: EdnaSitePage, own?: boolean) => isCut(page) || own && !page.own ? null : cell(0, page.samples);
  return ordered([...new Set([...inA.keys(), ...inB.keys()])].map((key) => {
    const x = inA.get(key), y = inB.get(key), info = (x ?? y)!;
    const left = x ? cell(x.samples_detected, a.samples) : missing(a, info.own), right = y ? cell(y.samples_detected, b.samples) : missing(b, info.own);
    return { key, ...(info.own ? { own: true } : {}), rank: info.rank, family: info.family, a: left, b: right, group: groupOf(left, right) };
  }));
}

/** Samples in each calendar month (January first), all years together. */
export function calendarMonths(page: EdnaSitePage): number[] {
  const out = Array<number>(12).fill(0);
  for (const m of page.samples_by_month) out[Number(m.month.slice(5, 7)) - 1] += m.samples;
  return out;
}
/** 1 when both sites were sampled with the same mix of calendar months, 0 when they share none. */
export function seasonOverlap(a: EdnaSitePage, b: EdnaSitePage): number {
  const x = calendarMonths(a), y = calendarMonths(b);
  const total = (v: number[]) => v.reduce((s, n) => s + n, 0) || 1;
  return x.reduce((sum, n, i) => sum + Math.min(n / total(x), y[i] / total(y)), 0);
}

export type SiteCaution = { kind: "few"; site: string; samples: number } | { kind: "season"; shared: number } | { kind: "years" } | { kind: "cut"; site: string; listed: number; taxa: number }
  | { kind: "methods" } | { kind: "names"; site: string; names: number };
export function siteCautions(a: EdnaSitePage, b: EdnaSitePage): SiteCaution[] {
  const out: SiteCaution[] = [];
  if (a.own?.dataset !== b.own?.dataset) out.push({ kind: "methods" });
  for (const [p, other] of [[a, b], [b, a]]) if (p.own?.unmatched && !other.own) out.push({ kind: "names", site: p.name, names: p.own.unmatched });
  for (const p of [a, b]) if (p.samples < FEW_SAMPLES) out.push({ kind: "few", site: p.name, samples: p.samples });
  if (seasonOverlap(a, b) < SEASON_OVERLAP) {
    const y = calendarMonths(b);
    out.push({ kind: "season", shared: calendarMonths(a).filter((n, i) => n > 0 && y[i] > 0).length });
  }
  if (a.first && a.last && b.first && b.last && (a.last < b.first || b.last < a.first)) out.push({ kind: "years" });
  for (const p of [a, b]) if (isCut(p)) out.push({ kind: "cut", site: p.name, listed: p.taxa_found.length, taxa: p.taxa });
  return out;
}

/** Shares by year or by calendar month. Both taxa are counted over the same samples. */
export function pairShares<K extends string>(a: ({ samples: number; detected: number } & Record<K, number>)[], b: ({ samples: number; detected: number } & Record<K, number>)[], key: K): Pair[] {
  const inA = new Map(a.map((r) => [r[key], r])), inB = new Map(b.map((r) => [r[key], r]));
  return [...new Set<number>([...inA.keys(), ...inB.keys()])].sort((x, y) => x - y).map((k) => {
    const x = inA.get(k as never), y = inB.get(k as never), samples = (x ?? y)!.samples;
    return { key: String(k), a: cell(x?.detected ?? 0, samples), b: cell(y?.detected ?? 0, samples) };
  });
}
/** Every site where at least one of the two was detected. These lists are complete, so a missing site means not detected.
 * Sites with few samples come after the others: one sample is always 0% or 100% and would otherwise fill the top. */
export function compareTaxonSites(a: EdnaTaxonPage, b: EdnaTaxonPage): CompareRow[] {
  const inA = new Map(a.sites_detected.map((s) => [s.id, s])), inB = new Map(b.sites_detected.map((s) => [s.id, s]));
  const rows = ordered([...new Set([...inA.keys(), ...inB.keys()])].map((key) => {
    const x = inA.get(key), y = inB.get(key), samples = (x ?? y)!.samples;
    const left = cell(x?.detected ?? 0, samples), right = cell(y?.detected ?? 0, samples);
    return { key, rank: null, family: null, a: left, b: right, group: groupOf(left, right) };
  }));
  const few = (r: CompareRow) => r.a!.samples < FEW_SAMPLES;
  return [...rows.filter((r) => !few(r)), ...rows.filter(few)];
}
/** The broader taxon when one name contains the other, such as a genus and one of its species. */
export function contains(a: EdnaTaxonPage, b: EdnaTaxonPage): { broad: string; narrow: string } | null {
  const holds = (x: EdnaTaxonPage, y: EdnaTaxonPage) => x.name !== y.name && ["genus", "family", "order", "class"].includes(x.rank) && y[x.rank as "genus"] === x.name;
  return holds(a, b) ? { broad: a.name, narrow: b.name } : holds(b, a) ? { broad: b.name, narrow: a.name } : null;
}

/** Names that tell the two apart, as a person's site may be called the same as OCEAN's or as one in another of their datasets. */
export function siteNames(a: EdnaSitePage, b: EdnaSitePage, mine: string): [string, string] {
  const name = (p: EdnaSitePage) => !p.own ? p.name : `${p.name} (${a.own && b.own ? p.own.name : mine})`;
  return [name(a), name(b)];
}
