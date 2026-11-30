"use client";
import { useEffect, useId, useState } from "react";
import type { CatalogueClient } from "./catalogue-service";
import type { CatalogueNode, EvidenceScope } from "./catalogue-contract";
import { COUNT_DATASETS, GUIDED_TOPICS, guidedQuestion, type GuidedFamily } from "./guided-questions";
import type { Locale } from "./model";

const say = (locale: Locale, en: string, ja: string) => locale === "en" ? en : ja;
type Datasets = { status: "loading" | "ready" | "error"; items: CatalogueNode[]; more: boolean };

/** Builds one supported question from a dataset and a topic; the server still checks it. */
export function GuidedQuestion({ locale, catalogue, snapshotId, scope, disabled, onAsk }: { locale: Locale; catalogue: CatalogueClient; snapshotId: string; scope: EvidenceScope; disabled: boolean; onAsk: (question: string) => void }) {
  const id = useId(), [retry, setRetry] = useState(0), [datasetId, setDatasetId] = useState(""), [topicId, setTopicId] = useState("");
  const [datasets, setDatasets] = useState<Datasets>({ status: "loading", items: [], more: false });
  const scopeKey = JSON.stringify(scope);
  useEffect(() => {
    const abort = new AbortController();
    setDatasets({ status: "loading", items: [], more: false }); setDatasetId(""); setTopicId("");
    catalogue.list({ snapshot_id: snapshotId, scope, filters: { roots: [], source_families: [], kinds: ["dataset"], authorities: [], search: null }, limit: 100 }, abort.signal)
      .then(page => { if (!abort.signal.aborted) setDatasets({ status: page.availability.status === "available" ? "ready" : "error", items: page.items.filter(node => node.source_family), more: page.next_cursor !== null }); })
      .catch(() => { if (!abort.signal.aborted) setDatasets({ status: "error", items: [], more: false }); });
    return () => abort.abort();
  }, [catalogue, snapshotId, scopeKey, retry]);
  const dataset = datasets.items.find(node => node.id === datasetId) ?? (datasets.items.length === 1 ? datasets.items[0] : undefined);
  const topics = dataset ? GUIDED_TOPICS.filter(topic => topic.families.includes(dataset.source_family as GuidedFamily)) : [];
  const topic = topics.find(item => item.id === topicId) ?? topics[0];
  const question = dataset && topic ? guidedQuestion(topic, dataset.id) : null;
  const title = (node: CatalogueNode) => datasets.items.filter(item => item.title[locale] === node.title[locale]).length > 1 ? `${node.title[locale]} (…${node.id.slice(-8)})` : node.title[locale];
  return <section className="rw-guided" aria-label={say(locale, "Ask about a dataset", "データセットについて質問")}>
    <h3>{say(locale, "Ask about a dataset", "データセットについて質問")}</h3>
    {datasets.status === "loading" && <p role="status">{say(locale, "Loading datasets…", "データセットを読み込んでいます…")}</p>}
    {datasets.status === "error" && <div role="alert"><p>{say(locale, "The datasets could not be loaded.", "データセットを読み込めませんでした。")}</p><button type="button" className="button subtle" onClick={() => setRetry(value => value + 1)}>{say(locale, "Try again", "再試行")}</button></div>}
    {datasets.status === "ready" && (!datasets.items.length ? <p>{say(locale, "There are no datasets in this conversation's data.", "このチャットのデータにはデータセットがありません。")}</p> : <form onSubmit={event => { event.preventDefault(); if (question && !disabled) onAsk(question); }}>
      <label htmlFor={`${id}-dataset`}>{say(locale, "Dataset", "データセット")}</label>
      <select id={`${id}-dataset`} value={dataset?.id ?? ""} onChange={event => { setDatasetId(event.target.value); setTopicId(""); }}><option value="" disabled>{say(locale, "Choose a dataset", "データセットを選択")}</option>{datasets.items.map(node => <option key={node.id} value={node.id}>{title(node)}</option>)}</select>
      {datasets.more && <p>{say(locale, "Showing the first 100 datasets.", "最初の100件のデータセットを表示しています。")}</p>}
      <label htmlFor={`${id}-topic`}>{say(locale, "What do you want to know?", "知りたいこと")}</label>
      <select id={`${id}-topic`} value={topic?.id ?? ""} disabled={!dataset} onChange={event => setTopicId(event.target.value)}>{!topic && <option value="">{say(locale, "Choose a dataset first", "先にデータセットを選択")}</option>}{topics.map(item => <option key={item.id} value={item.id}>{item.choice[locale]}</option>)}</select>
      <div className="rw-guided-actions"><button type="submit" className="button primary" disabled={disabled || !question}>{say(locale, "Ask", "質問する")}</button>
        <button type="button" className="button subtle" disabled={disabled} onClick={() => onAsk(COUNT_DATASETS)}>{say(locale, "Count all datasets", "全データセットを数える")}</button></div>
    </form>)}
  </section>;
}
