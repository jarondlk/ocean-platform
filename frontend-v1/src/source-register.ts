/** The reviewed source register: where each catalogue source came from. */
import type { CatalogueNode } from "./catalogue-contract.ts";

export type Text = { en: string; ja: string };
export type SourceFiles = { count: number; bytes: number; set_sha256: string; basis: Text; checked: Text };
export type SourceEntry = {
  id: string; parent?: string; title: Text;
  /** Catalogue objects this record describes; null for data only the data assistant uses. */
  match: { source_family: string; provider_project_id?: string } | null;
  assistant_source?: string; same_origin: string[];
  made_by: Text | null; original_source: { name: Text; url: string | null };
  how_obtained: Text | null; licence: Text | null; citation: Text | null;
  processing: Text[]; limits: Text[];
  reviewed: { on: string; by: string } | null;
  files: SourceFiles | null;
};
export type DataVersion = { set_sha256: string; count: number; bytes: number };
export type SourceRegister = { schema_version: "ocean-source-register-v1"; built: string; entries: SourceEntry[]; assistant_data?: DataVersion | null };
export type SourceFileList = { id: string; set_sha256: string; tsv: string };

const sha = /^[a-f0-9]{64}$/;
const isText = (v: any): v is Text => v !== null && typeof v === "object" && typeof v.en === "string" && typeof v.ja === "string";
const optionalText = (v: unknown) => v === null || isText(v);
const count = (v: unknown) => typeof v === "number" && Number.isSafeInteger(v) && v >= 0;

function entry(v: any): v is SourceEntry {
  return v !== null && typeof v === "object" && typeof v.id === "string" && isText(v.title)
    && (v.match === null || (typeof v.match?.source_family === "string"
      && (v.match.provider_project_id === undefined || typeof v.match.provider_project_id === "string")))
    && (v.assistant_source === undefined || typeof v.assistant_source === "string")
    && Array.isArray(v.same_origin) && v.same_origin.every((x: unknown) => typeof x === "string")
    && optionalText(v.made_by) && optionalText(v.how_obtained) && optionalText(v.licence) && optionalText(v.citation)
    && isText(v.original_source?.name) && (v.original_source.url === null || typeof v.original_source.url === "string")
    && Array.isArray(v.processing) && v.processing.every(isText) && Array.isArray(v.limits) && v.limits.every(isText)
    && (v.reviewed === null || (typeof v.reviewed?.on === "string" && typeof v.reviewed?.by === "string"))
    && (v.files === null || (count(v.files?.count) && count(v.files?.bytes) && sha.test(v.files?.set_sha256 ?? "")
      && isText(v.files.basis) && isText(v.files.checked)));
}

export function parseRegister(value: any): SourceRegister | null {
  return value?.schema_version === "ocean-source-register-v1" && typeof value.built === "string"
    && Array.isArray(value.entries) && value.entries.every(entry)
    && (value.assistant_data == null || (sha.test(value.assistant_data.set_sha256 ?? "") && count(value.assistant_data.count) && count(value.assistant_data.bytes)))
    ? value as SourceRegister : null;
}

export function parseFileList(value: any, expected: string): SourceFileList | null {
  return value && value.id === expected && sha.test(value.set_sha256 ?? "") && typeof value.tsv === "string" ? value : null;
}

/** The most specific entry for a catalogue object: its ANEMONE project, else its source. */
export function matchSource(register: SourceRegister, node: Pick<CatalogueNode, "source_family">, projectId?: unknown): SourceEntry | null {
  const family = register.entries.filter(e => e.match?.source_family === node.source_family);
  return (typeof projectId === "string" && family.find(e => e.match?.provider_project_id === projectId))
    || family.find(e => e.match?.provider_project_id === undefined) || null;
}

const recordId = /^[a-z0-9][a-z0-9-]{1,63}$/;
/** Context Catalog address of one source record; null for anything that is not a register id. */
export function sourceRecordUrl(id: unknown): string | null {
  return typeof id === "string" && recordId.test(id) && !id.startsWith("my-data-") ? `/?view=catalogue&source=${id}` : null;
}
export function sourceRecordId(search: string): string | null {
  const value = new URLSearchParams(search).get("source");
  return value !== null && recordId.test(value) ? value : null;
}

export function formatBytes(bytes: number, locale: "en" | "ja"): string {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = bytes, unit = 0;
  while (value >= 1000 && unit < units.length - 1) { value /= 1000; unit += 1; }
  return `${value.toLocaleString(locale === "en" ? "en-GB" : "ja-JP", { maximumFractionDigits: unit ? 1 : 0 })} ${units[unit]}`;
}
