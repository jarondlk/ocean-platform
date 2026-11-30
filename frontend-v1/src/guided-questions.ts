/**
 * Research accepts a fixed set of exact questions. This module is the only
 * place that writes them for the guided builder and shows them readably.
 * CTD and metagenome counts are left out: the parser cannot name their table.
 * Every template is checked against the server parser in
 * tests/test_guided_question_contract.py.
 */
import type { Locale } from "./model";

export type GuidedFamily = "ctd" | "metagenome" | "remote_sensing" | "edna_metabarcoding";
type Text = Readonly<Record<Locale, string>>;
export type GuidedTopic = { id: string; families: readonly GuidedFamily[]; template: string; choice: Text; asked: Text };

/** Template placeholders: {id} is an exact catalogue dataset ID. */
export const GUIDED_TOPICS: readonly GuidedTopic[] = [
  { id: "describe", families: ["ctd", "metagenome", "remote_sensing", "edna_metabarcoding"], template: 'Find dataset "{id}"',
    choice: { en: "What is this dataset?", ja: "このデータセットの内容" }, asked: { en: "What is the {name}?", ja: "{name}の内容は？" } },
  { id: "coverage", families: ["ctd", "metagenome", "remote_sensing"], template: 'Show coverage for dataset "{id}"',
    choice: { en: "What does it cover?", ja: "データの範囲" }, asked: { en: "What does the {name} cover?", ja: "{name}の範囲は？" } },
  { id: "sst-count", families: ["remote_sensing"], template: 'Run operation "c11.count" version "c11-v1" on dataset "{id}"',
    choice: { en: "How many temperature values?", ja: "水温の値の数" }, asked: { en: "How many temperature values are in the {name}?", ja: "{name}の水温の値の数は？" } },
  { id: "sst-summary", families: ["remote_sensing"], template: 'Run operation "c11.summary" version "c11-v1" on dataset "{id}"',
    choice: { en: "Lowest, highest and average of the stored values", ja: "保存された値の最低・最高・平均" }, asked: { en: "What are the lowest, highest and average stored values in the {name}?", ja: "{name}に保存された値の最低・最高・平均は？" } },
];
export const COUNT_DATASETS = "How many datasets are in the current context?";
/** The exact server identifier rule; anything else cannot be quoted safely. */
const DATASET_ID = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,255}$/;

export function guidedQuestion(topic: GuidedTopic, datasetId: string): string | null {
  return DATASET_ID.test(datasetId) ? topic.template.replace("{id}", datasetId) : null;
}

function datasetName(id: string, locale: Locale): string {
  const family = /^beta:(ctd|metagenome|sst|edna):/.exec(id)?.[1];
  const label = family && ({ ctd: "CTD", metagenome: locale === "en" ? "metagenome" : "メタゲノム", sst: "SST", edna: "eDNA" } as Record<string, string>)[family];
  // Several eDNA datasets share one family, so a short ID tells them apart.
  const suffix = family && family !== "edna" ? "" : ` (${id.length > 14 ? `…${id.slice(-8)}` : id})`;
  return locale === "en" ? `${label ? `${label} ` : ""}dataset${suffix}` : `${label ?? ""}データセット${suffix}`;
}

/** Readable text for an exact guided question; anything else is returned unchanged. */
export function readableQuestion(question: string, locale: Locale): string {
  for (const topic of GUIDED_TOPICS) {
    const [before, after] = topic.template.split("{id}");
    if (!question.startsWith(before) || !question.endsWith(after)) continue;
    const id = question.slice(before.length, question.length - after.length);
    if (DATASET_ID.test(id)) return topic.asked[locale].replace("{name}", datasetName(id, locale));
  }
  return question;
}
