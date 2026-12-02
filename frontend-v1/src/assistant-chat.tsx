"use client";
import { useEffect, useRef, useState } from "react";
import { ArrowUp, Plus, Square } from "lucide-react";
import { Markdown } from "./markdown";
import type { Locale } from "./model";
import "./assistant-chat.css";

type Tool = { name: string; args?: Record<string, unknown> };
type Source = { name: string; url: string | null };
export type ChatMessage = { role: "user" | "assistant"; text: string; tools?: Tool[]; sources?: Source[]; status?: "streaming" | "done" | "error" };
type Fetcher = (path: string, init?: RequestInit) => Promise<Response>;
const say = (locale: Locale, en: string, ja: string) => locale === "en" ? en : ja;
const PATH = "/research/assistant/chat";
const MAX_HISTORY = 20;

const TOOL_LABELS: Record<string, readonly [string, string]> = {
  overview: ["Checked what data exists", "データの概要を確認"], find_places: ["Looked up the place", "場所を検索"],
  list_samples: ["Listed eDNA samples", "eDNA試料を一覧"], sample_taxa: ["Read the taxa in a sample", "試料の分類群を確認"],
  detection_frequency: ["Counted detection frequency", "検出頻度を集計"], compare_by_sst: ["Compared warmer and cooler samples", "高水温・低水温の試料を比較"],
  sst_summary: ["Summarized satellite SST at samples", "試料地点の衛星海面水温を集計"], area_sst_series: ["Read the daily SST series", "日別の海面水温を確認"],
  ctd_profiles: ["Summarized CTD profiles", "CTD観測を集計"], explain_limits: ["Checked the data's limits", "データの限界を確認"],
};
export const EXAMPLES: readonly (readonly [string, string])[] = [
  ["How many sampling locations are recorded in ANEMONE?", "ANEMONEには何か所の採水地点がありますか？"],
  ["Show one eDNA sample from Mutsu Bay and the fish detected in it.", "陸奥湾で採水された試料を1件示し、検出された魚を教えてください。"],
  ["Which fish were most often detected along the Miyagi coast from 2020 to 2023?", "2020〜2023年の宮城県沿岸で最も多く検出された魚は？"],
  ["How does June water temperature relate to Japanese anchovy detection in Miyagi?", "宮城県で6月の水温とカタクチイワシの検出には関係がありますか？"],
  ["Can eDNA read counts tell us how many fish were present?", "環境DNAのリード数から魚の数はわかりますか？"],
];
export const toolLabel = (name: string, locale: Locale) => TOOL_LABELS[name]?.[locale === "en" ? 0 : 1] ?? name;

/** Read newline-delimited JSON events from a streamed response. */
export async function* readEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<Record<string, unknown>> {
  const reader = body.getReader(), decoder = new TextDecoder(); let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });
    let newline;
    while ((newline = buffer.indexOf("\n")) >= 0) {
      const line = buffer.slice(0, newline).trim(); buffer = buffer.slice(newline + 1);
      if (line) yield JSON.parse(line);
    }
    if (done) { if (buffer.trim()) yield JSON.parse(buffer); return; }
  }
}

function storageKey(accessKey: string) { return `ocean.assistant.v1.${accessKey}`; }
function load(accessKey: string): ChatMessage[] {
  try {
    const raw = localStorage.getItem(storageKey(accessKey)); if (!raw) return [];
    const value = JSON.parse(raw);
    return Array.isArray(value) ? value.filter(m => m && (m.role === "user" || m.role === "assistant") && typeof m.text === "string").slice(-60) : [];
  } catch { return []; }
}

export function AssistantChat({ locale, accessKey, fetcher, onAccessLost, starter, onStarterUsed }: { locale: Locale; accessKey: string; fetcher?: Fetcher; onAccessLost?: () => void; starter?: string; onStarterUsed?: () => void }) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState(""), [busy, setBusy] = useState(false), [notice, setNotice] = useState("");
  const abort = useRef<AbortController | null>(null), end = useRef<HTMLDivElement | null>(null), loaded = useRef(false);
  useEffect(() => { setMessages(load(accessKey)); loaded.current = true; }, [accessKey]);
  useEffect(() => {
    if (!loaded.current) return;
    try { localStorage.setItem(storageKey(accessKey), JSON.stringify(messages.filter(m => m.status !== "streaming").slice(-60))); } catch { /* storage is optional */ }
    end.current?.scrollIntoView({ block: "end" });
  }, [messages, accessKey]);
  useEffect(() => () => abort.current?.abort(), []);
  // A question chosen on the home page is asked once the saved chat has loaded.
  useEffect(() => { if (starter && loaded.current && fetcher) { onStarterUsed?.(); void send(starter); } }, [starter, messages.length === 0 && loaded.current]);

  const update = (change: (last: ChatMessage) => ChatMessage) => setMessages(current => [...current.slice(0, -1), change(current[current.length - 1])]);
  const send = async (text: string) => {
    const question = text.trim();
    if (!question || busy || !fetcher) return;
    const prior = messages.filter(m => m.status !== "error" && m.text.trim()).slice(-MAX_HISTORY).map(m => ({ role: m.role, text: m.text.slice(0, 8000) }));
    setDraft(""); setNotice(""); setBusy(true);
    setMessages(current => [...current, { role: "user", text: question }, { role: "assistant", text: "", tools: [], status: "streaming" }]);
    const controller = new AbortController(); abort.current = controller;
    try {
      const response = await fetcher(PATH, { method: "POST", signal: controller.signal, headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ messages: [...prior, { role: "user", text: question.slice(0, 8000) }], locale }) });
      if (response.status === 401 || response.status === 403) { onAccessLost?.(); throw new Error("access"); }
      if (response.status === 429) {
        update(last => ({ ...last, status: "error", text: say(locale, "The daily question limit has been reached. Please try again tomorrow.", "本日の質問数の上限に達しました。明日もう一度お試しください。") }));
        return;
      }
      if (!response.ok || !response.body) throw new Error("unavailable");
      for await (const event of readEvents(response.body)) {
        if (event.type === "tool") update(last => ({ ...last, tools: [...(last.tools ?? []), { name: String(event.name), args: event.args as Record<string, unknown> }] }));
        else if (event.type === "text") update(last => ({ ...last, text: last.text + String(event.delta) }));
        else if (event.type === "done") update(last => ({ ...last, text: String(event.answer || last.text), sources: (event.sources as Source[]) ?? [], status: "done" }));
        else if (event.type === "error") throw new Error("stream");
      }
      update(last => last.status === "streaming" ? { ...last, status: last.text ? "done" : "error" } : last);
    } catch (error) {
      const stopped = (error as Error)?.name === "AbortError";
      update(last => ({ ...last, status: stopped && last.text ? "done" : "error",
        text: stopped ? last.text || say(locale, "Stopped.", "停止しました。") : say(locale, "The assistant could not answer just now. Please try again.", "現在回答できませんでした。もう一度お試しください。") }));
    } finally { setBusy(false); abort.current = null; }
  };
  const reset = () => { if (busy) return; setMessages([]); setNotice(say(locale, "Started a new chat.", "新しいチャットを開始しました。")); };

  return <section className="assistant" aria-label={say(locale, "Ask OCEAN", "OCEANに質問")}>
    <div className="assistant-log" aria-live="polite">
      {!messages.length && <div className="assistant-empty">
        <h2>{say(locale, "Ask about Japan's coastal ocean data", "日本沿岸の海洋データについて質問")}</h2>
        <p>{say(locale, "Answers use ANEMONE eDNA samples (2017–2023), satellite sea-surface temperature and CTD profiles, with their sources and limits.", "ANEMONEの環境DNA試料（2017〜2023年）、衛星海面水温、CTD観測をもとに、出典と限界を示して回答します。")}</p>
        <div className="assistant-examples">{EXAMPLES.map(example => <button key={example[0]} type="button" disabled={!fetcher} onClick={() => void send(example[locale === "en" ? 0 : 1])}>{example[locale === "en" ? 0 : 1]}</button>)}</div>
      </div>}
      {messages.map((message, index) => message.role === "user"
        ? <div key={index} className="assistant-user"><p>{message.text}</p></div>
        : <article key={index} className={`assistant-answer ${message.status ?? ""}`}>
          {!!message.tools?.length && <details className="assistant-steps" open={message.status === "streaming"}>
            <summary>{say(locale, `Steps (${message.tools.length})`, `処理手順（${message.tools.length}）`)}</summary>
            <ol>{message.tools.map((tool, j) => <li key={j}>{toolLabel(tool.name, locale)}</li>)}</ol>
          </details>}
          {message.text ? <Markdown text={message.text} /> : message.status === "streaming" && <p className="assistant-thinking">{say(locale, "Looking at the data…", "データを確認しています…")}</p>}
          {message.status === "error" && <p className="assistant-error" role="alert">{message.text}</p>}
          {!!message.sources?.length && <footer className="assistant-sources"><span>{say(locale, "Sources", "出典")}:</span>
            {message.sources.map(source => source.url ? <a key={source.name} href={source.url} target="_blank" rel="noreferrer noopener">{source.name}</a> : <span key={source.name}>{source.name}</span>)}</footer>}
        </article>)}
      <div ref={end} />
    </div>
    <form className="assistant-composer" onSubmit={event => { event.preventDefault(); void send(draft); }}>
      <textarea aria-label={say(locale, "Your question", "質問")} value={draft} maxLength={8000} rows={2} disabled={!fetcher}
        placeholder={fetcher ? say(locale, "Ask a question about the data…", "データについて質問…") : say(locale, "The assistant is available on the signed-in beta.", "アシスタントはサインインしたベータ版で利用できます。")}
        onChange={event => setDraft(event.target.value)}
        onKeyDown={event => { if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); void send(draft); } }} />
      <div className="assistant-actions">
        <button type="button" className="button subtle" onClick={reset} disabled={busy || !messages.length}><Plus size={15} />{say(locale, "New chat", "新しいチャット")}</button>
        {busy ? <button type="button" className="button secondary" onClick={() => abort.current?.abort()}><Square size={14} />{say(locale, "Stop", "停止")}</button>
          : <button type="submit" className="button primary" disabled={!draft.trim() || !fetcher}><ArrowUp size={15} />{say(locale, "Ask", "質問する")}</button>}
      </div>
      <p className="assistant-note">{notice || say(locale, "Answers are drawn from the data by an AI model and are not scientifically reviewed. Check the sources.", "回答はAIモデルがデータから作成したもので、科学的なレビューは受けていません。出典を確認してください。")}</p>
    </form>
  </section>;
}
