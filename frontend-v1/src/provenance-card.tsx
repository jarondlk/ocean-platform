"use client";

import { useEffect, useState, type ReactNode } from "react";
import { Download, ExternalLink } from "lucide-react";
import type { CatalogueNode } from "./catalogue-contract";
import type { CatalogueClient } from "./catalogue-service";
import { formatBytes, matchSource, type SourceEntry, type SourceRegister, type Text } from "./source-register";
import type { Locale } from "./model";

const say = (locale: Locale, en: string, ja: string) => locale === "en" ? en : ja;
// One register request per client; a failed request is retried on the next open.
const registers = new WeakMap<CatalogueClient, Promise<SourceRegister>>();

function loadRegister(client: CatalogueClient): Promise<SourceRegister> {
  let pending = registers.get(client);
  if (!pending) {
    pending = client.sources!();
    pending.catch(() => registers.delete(client));
    registers.set(client, pending);
  }
  return pending;
}

type State = { status: "loading" } | { status: "ready"; entry: SourceEntry | null } | { status: "error" };

/** Plain-language provenance for one catalogue object, with files and technical detail folded away. */
export function ProvenanceCard({ client, node, projectId, locale, technical }: { client: CatalogueClient; node: Pick<CatalogueNode, "source_family">; projectId?: unknown; locale: Locale; technical: ReactNode }) {
  const [state, setState] = useState<State>({ status: "loading" });
  useEffect(() => {
    if (!client.sources || !node.source_family) { setState({ status: "ready", entry: null }); return; }
    let live = true;
    setState({ status: "loading" });
    loadRegister(client).then((register) => { if (live) setState({ status: "ready", entry: matchSource(register, node, projectId) }); })
      .catch(() => { if (live) setState({ status: "error" }); });
    return () => { live = false; };
  }, [client, node.source_family, projectId]);

  const text = (value: Text | null) => value ? value[locale] : <span className="pv-missing">{say(locale, "Not recorded", "記録なし")}</span>;
  const technicalDetails = <details className="pv-fold"><summary>{say(locale, "Technical details", "技術的な詳細")}</summary>{technical}</details>;
  if (state.status === "loading") return <div className="cb-loading" role="status">{say(locale, "Loading source record…", "出典の記録を読み込み中…")}</div>;
  if (state.status === "error" || !state.entry) return <>
    <p className="cb-qualification">{state.status === "error"
      ? say(locale, "The source record could not be loaded. Try again later.", "出典の記録を読み込めませんでした。後でもう一度お試しください。")
      : say(locale, "No source record has been written for this item yet.", "この項目の出典の記録はまだありません。")}</p>
    {technicalDetails}
  </>;

  const entry = state.entry;
  const source = entry.original_source;
  return <section className="pv-card" aria-label={say(locale, "Where this data comes from", "このデータの出典")}>
    <header><h3>{entry.title[locale]}</h3><span className={entry.reviewed ? "pv-review" : "pv-review pv-pending"}>{entry.reviewed
      ? say(locale, `Record last reviewed ${entry.reviewed.on} by ${entry.reviewed.by}`, `記録の最終確認：${entry.reviewed.on}（${entry.reviewed.by}）`)
      : say(locale, "Record not yet reviewed", "記録は未確認です")}</span></header>
    <dl className="pv-facts">
      <div><dt>{say(locale, "Who made it", "作成者")}</dt><dd>{text(entry.made_by)}</dd></div>
      <div><dt>{say(locale, "Original source", "元の出典")}</dt><dd>{source.url
        ? <a href={source.url} target="_blank" rel="noopener noreferrer">{source.name[locale]}<ExternalLink size={11} aria-hidden /></a>
        : source.name[locale]}</dd></div>
      <div><dt>{say(locale, "How we got it", "入手方法")}</dt><dd>{text(entry.how_obtained)}</dd></div>
      <div><dt>{say(locale, "Licence", "ライセンス")}</dt><dd>{text(entry.licence)}</dd></div>
      <div><dt>{say(locale, "How to cite", "引用方法")}</dt><dd>{text(entry.citation)}</dd></div>
    </dl>
    <h4>{say(locale, "What we did to it", "OCEAN での処理")}</h4>
    <ul>{entry.processing.map((item, index) => <li key={index}>{item[locale]}</li>)}</ul>
    <h4>{say(locale, "What it can't tell you", "このデータで分からないこと")}</h4>
    <ul>{entry.limits.map((item, index) => <li key={index}>{item[locale]}</li>)}</ul>
    <FileFold client={client} entry={entry} locale={locale} />
    {technicalDetails}
  </section>;
}

function FileFold({ client, entry, locale }: { client: CatalogueClient; entry: SourceEntry; locale: Locale }) {
  const [download, setDownload] = useState<"idle" | "busy" | "failed">("idle");
  const files = entry.files;
  async function save() {
    if (!client.sourceFiles) return;
    setDownload("busy");
    try {
      const list = await client.sourceFiles(entry.id);
      const url = URL.createObjectURL(new Blob([list.tsv], { type: "text/tab-separated-values" }));
      const link = Object.assign(document.createElement("a"), { href: url, download: `${entry.id}-files.tsv` });
      document.body.append(link); link.click(); link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      setDownload("idle");
    } catch { setDownload("failed"); }
  }
  return <details className="pv-fold"><summary>{say(locale, "Files and checksums", "ファイルとチェックサム")}</summary>
    <p>{files.basis[locale]}</p>
    <dl className="pv-facts">
      <div><dt>{say(locale, "Files", "ファイル数")}</dt><dd>{files.count.toLocaleString(locale === "en" ? "en-GB" : "ja-JP")}</dd></div>
      <div><dt>{say(locale, "Total size", "合計サイズ")}</dt><dd>{formatBytes(files.bytes, locale)}</dd></div>
      <div><dt>{say(locale, "Set checksum", "セットのチェックサム")}</dt><dd><code>{files.set_sha256}</code><small>{say(locale, "SHA-256 of the downloadable file list", "ダウンロードできるファイル一覧の SHA-256")}</small></dd></div>
      <div><dt>{say(locale, "Checked", "確認")}</dt><dd>{files.checked[locale]}</dd></div>
    </dl>
    {client.sourceFiles && <button className="button secondary pv-download" onClick={save} disabled={download === "busy"}><Download size={14} aria-hidden />{download === "busy" ? say(locale, "Preparing…", "準備中…") : say(locale, "Download file list (.tsv)", "ファイル一覧をダウンロード（.tsv）")}</button>}
    {download === "failed" && <p className="pv-missing" role="alert">{say(locale, "The file list could not be downloaded.", "ファイル一覧をダウンロードできませんでした。")}</p>}
  </details>;
}
