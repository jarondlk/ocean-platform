/** Review status shown for catalogue data.
 *
 * The sealed collections record `not_reviewed` and cannot be edited. On 2026-12-23 the data owner
 * stated that the data available then had been reviewed internally; no reviewer or date is recorded.
 * That covers these four collections only: anything published later starts as "Not reviewed".
 */
import type { Locale } from "./model";

export const INTERNALLY_REVIEWED: ReadonlySet<string> = new Set([
  "50bfdf551337e0b2ff1db4f1df83fe075c6a6b980cb8659f36d614d4d8bca459", // Onagawa CTD
  "3619da772ec351fb1308720c91c47f71545fbb026d5fd14290508ed794a21175", // Metagenome
  "bbdd9dccff2173552076e7883606c38b0c7093aa0d3b3f359d53f49c9ad3c6b6", // MUR regional SST
  "f24636cb28e4e7e8d263ce4d9aeefba8deb70dfeca3218813c4af7435a3f440e", // ANEMONE eDNA
]);
const say = (locale: Locale, en: string, ja: string) => locale === "en" ? en : ja;

export type ReviewState = "approved" | "internal" | "none";

/** `review` is the sealed value; only an untouched `not_reviewed` is covered by the owner's statement. */
export function reviewState(snapshotId: string, review: string | null): ReviewState {
  if (review === "approved") return "approved";
  return review === "not_reviewed" && INTERNALLY_REVIEWED.has(snapshotId) ? "internal" : "none";
}
export function reviewLabel(state: ReviewState, locale: Locale): string {
  if (state === "approved") return say(locale, "Reviewed", "レビュー済み");
  if (state === "internal") return say(locale, "Internally reviewed", "内部レビュー済み");
  return say(locale, "Not reviewed", "未レビュー");
}
/** One sealed collection name still says "unreviewed"; drop that word where the statement applies. */
export function collectionLabel(snapshotId: string, label: { en: string; ja: string }, locale: Locale): string {
  return INTERNALLY_REVIEWED.has(snapshotId) ? label[locale].replace("unreviewed ", "").replace("未審査の", "") : label[locale];
}
