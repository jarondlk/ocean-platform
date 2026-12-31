"use client";
import { sourceRecordUrl } from "./source-register";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Archive, ArchiveRestore, ArrowUp, ChevronDown, ChevronRight, PanelLeft, Pencil, Plus, RotateCcw, Square, Trash2 } from "lucide-react";
import { archiveChat, confirmDeleted, createChat, deleteChat, emptyStore, fillChat, isRefused, keepBoth, loadStore, markSynced, mergeServer, pendingUploads, renameChat, saveStore, setMessages as setChatMessages, sorted, type Chat, type ChatStore } from "./chat-store";
import { deleteSaved, getChat, listChats, saveChat } from "./chat-sync";
import { Markdown } from "./markdown";
import { keepFigures, laterFigures, parseFigures, type StoredFigure } from "./answer-figures";
import { AnswerFigures } from "./answer-figures-view";
import { estimateText, parseEstimate, type Estimate } from "./answer-estimate";
import { datasetUrl, listUrl, ownSource, type MyDataClient } from "./my-data";
import type { Locale } from "./model";
import { useFocusBoundary } from "./application-shell";
import { openElsewhere, useFollow, useRefocus } from "./page-hooks";
import "./assistant-chat.css";

type Tool = { name: string; args?: Record<string, unknown> };
type Source = { name: string; url: string | null; id?: string };
export type ChatMessage = { role: "user" | "assistant"; text: string; tools?: Tool[]; sources?: Source[]; figures?: StoredFigure[]; status?: "streaming" | "done" | "error" };
type Fetcher = (path: string, init?: RequestInit) => Promise<Response>;
const say = (locale: Locale, en: string, ja: string) => locale === "en" ? en : ja;
const PATH = "/research/assistant/chat";
const MAX_HISTORY = 20;
const SYNC_DELAY = 1200, REFRESH_AFTER = 30_000;
/** How this browser's chats stand with the account: "local" when there is no signed-in service. */
type SyncState = "local" | "loading" | "saved" | "offline" | "full";

const TOOL_LABELS: Record<string, readonly [string, string]> = {
  overview: ["Checked what data exists", "データの概要を確認"], find_places: ["Looked up the place", "場所を検索"],
  list_samples: ["Listed eDNA samples", "eDNA試料を一覧"], sample_taxa: ["Read the taxa in a sample", "試料の分類群を確認"],
  detection_frequency: ["Counted detection frequency", "検出頻度を集計"], compare_by_sst: ["Compared warmer and cooler samples", "高水温・低水温の試料を比較"],
  sst_summary: ["Summarized satellite SST at samples", "試料地点の衛星海面水温を集計"], area_sst_series: ["Read the daily SST series", "日別の海面水温を確認"],
  ctd_profiles: ["Summarized CTD profiles", "CTD観測を集計"], explain_limits: ["Checked the data's limits", "データの限界を確認"],
  my_datasets: ["Looked at your datasets", "自分のデータセットを確認"], my_samples: ["Listed your samples", "自分の試料を一覧"],
  my_sample_taxa: ["Read the taxa in your sample", "自分の試料の分類群を確認"], my_detection_frequency: ["Counted detections in your data", "自分のデータの検出頻度を集計"],
  my_sst_summary: ["Summarized satellite temperature at your samples", "自分の試料の衛星海面水温を集計"],
  compare_my_samples_by_sst: ["Compared your samples from warmer and cooler water", "自分の試料を高水温・低水温で比較"],
  compare_my_site: ["Compared your site with OCEAN's nearby", "自分の地点を近くのOCEANの地点と比較"],
  my_logger_temperature: ["Summarized your loggers' temperatures", "自分のロガーの水温を集計"],
  my_casts: ["Listed your CTD casts", "自分のCTD観測を一覧"], my_ctd_profiles: ["Summarized your CTD measurements", "自分のCTD測定値を集計"],
};
export const EXAMPLES: readonly (readonly [string, string])[] = [
  ["How many sampling locations are recorded in ANEMONE?", "ANEMONEには何か所の採水地点がありますか？"],
  ["Show one eDNA sample from Mutsu Bay and the fish detected in it.", "陸奥湾で採水された試料を1件示し、検出された魚を教えてください。"],
  ["Which fish were most often detected along the Miyagi coast from 2020 to 2023?", "2020〜2023年の宮城県沿岸で最も多く検出された魚は？"],
  ["How does June water temperature relate to Japanese anchovy detection in Miyagi?", "宮城県で6月の水温とカタクチイワシの検出には関係がありますか？"],
  ["Can eDNA read counts tell us how many fish were present?", "環境DNAのリード数から魚の数はわかりますか？"],
];
const LIMIT_REACHED = ["The daily question limit has been reached. Please try again tomorrow.", "本日の質問数の上限に達しました。明日もう一度お試しください。"] as const;
const TOO_FAST = ["Too many questions in a short time. Please wait a minute and try again.", "短時間に質問が集中しています。1分ほど待ってからもう一度お試しください。"] as const;
/** "Looking at the data… · about 6 s left", refreshed every second. */
function Thinking({ locale, estimate }: { locale: Locale; estimate: Estimate | null }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!estimate) return;
    setNow(Date.now());
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [estimate]);
  return <p className="assistant-thinking">{say(locale, "Looking at the data…", "データを確認しています…")}
    {estimate && <span className="assistant-eta" title={say(locale, `Usually ${Math.round(estimate.seconds)} s, rarely over ${Math.round(estimate.upper)} s, from OCEAN's latest timing tests.`, `通常${Math.round(estimate.seconds)}秒、長くても${Math.round(estimate.upper)}秒程度（最新の計測による）。`)}>
      {" · "}{estimateText(estimate, now, locale)}</span>}</p>;
}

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

const CUT_OFF = ["The answer stopped before it was finished. Please try again.", "回答が途中で止まりました。もう一度お試しください。"] as const;

/** A reply whose stream ended: without the closing event it was cut off, even if some of its text had arrived. */
export const endReply = (last: ChatMessage, locale: Locale): ChatMessage =>
  last.status === "streaming" ? { ...last, text: say(locale, CUT_OFF[0], CUT_OFF[1]), status: "error" } : last;

/** The text of a finished reply. One the model could not finish says so in the text itself, so that saved copies say it too. */
export const finished = (answer: string, incomplete: boolean, locale: Locale) => !incomplete ? answer
  : `${answer}\n\n*${say(locale, "This answer was cut off before its end. Try a narrower question.", "この回答は途中で切れています。範囲を絞って質問してください。")}*`.trim();

/** The text of a reply, or what went wrong with it (once, and never blank). */
export function ReplyText({ message, locale, waiting, children }: { message: ChatMessage; locale: Locale; waiting?: ReactNode; children?: ReactNode }) {
  if (message.status === "error") return <div className="assistant-error" role="alert"><p>{message.text || say(locale, CUT_OFF[0], CUT_OFF[1])}</p>{children}</div>;
  return message.text ? <Markdown text={message.text} /> : message.status === "streaming" ? waiting : null;
}

/** Short date for the chat list. */
function when(time: number, locale: Locale, now = Date.now()) {
  if (!time) return "";
  const date = new Date(time), today = new Date(now);
  const sameDay = date.toDateString() === today.toDateString();
  return new Intl.DateTimeFormat(locale === "en" ? "en-GB" : "ja-JP", sameDay ? { hour: "2-digit", minute: "2-digit" } : { month: "short", day: "numeric" }).format(date);
}

function ChatRow({ chat, active, locale, editing, confirming, disabled, onOpen, onRename, onStartRename, onCancelRename, onBack, onArchive, onAskDelete, onDelete, onCancelDelete }: {
  chat: Chat; active: boolean; locale: Locale; editing: boolean; confirming: boolean; disabled: boolean;
  onOpen(): void; onRename(title: string): void; onStartRename(): void; onCancelRename(): void; /** The row is about to be shown as usual again, by key. */ onBack(): void; onArchive(): void; onAskDelete(): void; onDelete(): void; onCancelDelete(): void;
}) {
  const title = chat.title || say(locale, "New chat", "新しいチャット");
  if (confirming) return <li key="ask" className="chat-row confirming">
    <span id={`ask-${chat.id}`}>{say(locale, "Delete this chat? This cannot be undone.", "このチャットを削除しますか？元に戻せません。")}</span>
    <div><button type="button" className="button chat-delete" aria-describedby={`ask-${chat.id}`} onClick={onDelete}>{say(locale, "Delete", "削除")}</button>
      <button type="button" className="button subtle" autoFocus aria-describedby={`ask-${chat.id}`} onClick={() => { onBack(); onCancelDelete(); }}>{say(locale, "Cancel", "キャンセル")}</button></div>
  </li>;
  if (editing) return <li key="edit" className="chat-row editing">
    <input aria-label={say(locale, "Chat name", "チャット名")} defaultValue={chat.title} maxLength={80} autoFocus onFocus={event => event.currentTarget.select()}
      onKeyDown={event => { if (event.key === "Enter" && !event.nativeEvent.isComposing) { onBack(); onRename(event.currentTarget.value); }
        else if (event.key === "Escape") { event.nativeEvent.stopImmediatePropagation(); onBack(); onCancelRename(); } }} // not also the list's Escape
      onBlur={event => onRename(event.currentTarget.value)} />
  </li>;
  return <li className={`chat-row${active ? " active" : ""}`}>
    <button type="button" id={`chat-${chat.id}`} className="chat-open" aria-current={active ? "true" : undefined} onClick={onOpen} title={title}>
      <span className="chat-title">{title}</span><span className="chat-when">{when(chat.updated, locale)}</span>
    </button>
    <div className="chat-tools">
      <button type="button" aria-label={say(locale, `Rename “${title}”`, `「${title}」の名前を変更`)} title={say(locale, "Rename", "名前を変更")} onClick={onStartRename}><Pencil size={14} /></button>
      <button type="button" disabled={disabled} aria-label={chat.archived ? say(locale, `Restore “${title}”`, `「${title}」を戻す`) : say(locale, `Archive “${title}”`, `「${title}」をアーカイブ`)}
        title={chat.archived ? say(locale, "Restore", "戻す") : say(locale, "Archive", "アーカイブ")} onClick={onArchive}>{chat.archived ? <ArchiveRestore size={14} /> : <Archive size={14} />}</button>
      <button type="button" disabled={disabled} aria-label={say(locale, `Delete “${title}”`, `「${title}」を削除`)} title={say(locale, "Delete", "削除")} onClick={onAskDelete}><Trash2 size={14} /></button>
    </div>
  </li>;
}

/** The person's own datasets that answers may use, so it is never a surprise what a question can reach. */
export function OwnInUse({ datasets, locale }: { datasets: { id: string; name: string }[]; locale: Locale }) {
  if (!datasets.length) return null;
  const url = datasets.length === 1 ? datasetUrl(datasets[0].id) : listUrl();
  return <p className="assistant-own">{say(locale, "Answers can also use your data: ", "自分のデータも回答に使用できます：")}<a href={url} onClick={event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault(); openElsewhere(url);
  }}>{datasets.length === 1 ? datasets[0].name : say(locale, `${datasets.length} datasets`, `${datasets.length}件のデータセット`)}</a></p>;
}

export function AnswerSources({ sources, locale }: { sources: Source[]; locale: Locale }) {
  return <footer className="assistant-sources"><span>{say(locale, "Sources", "出典")}:</span>
    {sources.map(source => { const own = ownSource(source.id); return <span key={`${source.id ?? ""}:${source.name}`} className="assistant-source">
      {own ? <span>{say(locale, "Your data: ", "自分のデータ：")}<a href={datasetUrl(own)} target="_blank" rel="noopener">{source.name}</a></span>
        : source.url ? <a href={source.url} target="_blank" rel="noreferrer noopener">{source.name}</a> : <span>{source.name}</span>}
      {sourceRecordUrl(source.id) && <a className="assistant-source-record" href={sourceRecordUrl(source.id)!} target="_blank" rel="noopener">{say(locale, "About this source", "この出典について")}</a>}</span>; })}</footer>;
}

export function AssistantChat({ locale, userId, fetcher, mine, onAccessLost, starter, onStarterUsed, shown = true }: { locale: Locale; userId: string; fetcher?: Fetcher; mine?: MyDataClient; onAccessLost?: () => void; starter?: string; onStarterUsed?: () => void; /** False while another section is open: an answer goes on, and is here on return. */ shown?: boolean }) {
  const [store, setStore] = useState<ChatStore>(emptyStore);
  const [draft, setDraft] = useState(""), [busy, setBusy] = useState<string | null>(null), [notice, setNotice] = useState("");
  const [tooNew, setTooNew] = useState<string | null>(null);  // a chat saved by a newer version of this page
  const [showArchived, setShowArchived] = useState(false), [listOpen, setListOpen] = useState(false);
  const [estimate, setEstimate] = useState<Estimate | null>(null), [own, setOwn] = useState<{ id: string; name: string }[]>([]);
  const list = useRef<HTMLElement>(null), refocus = useRefocus();
  useFocusBoundary(listOpen, list, () => setListOpen(false));
  useEffect(() => {
    // Beside the chat on wide windows, over it on narrow ones (assistant-chat.css).
    const wide = window.matchMedia("(min-width: 861px)"), close = () => { if (wide.matches) setListOpen(false); };
    wide.addEventListener("change", close); return () => wide.removeEventListener("change", close);
  }, []);
  useEffect(() => { if (!shown) setListOpen(false); }, [shown]);
  const tell = (text: string) => setNotice(now => now === text ? `${text}\u00a0` : text); // said again also when it is the same
  const [editing, setEditing] = useState<string | null>(null), [confirming, setConfirming] = useState<string | null>(null);
  const abort = useRef<AbortController | null>(null), end = useRef<HTMLDivElement | null>(null), [loaded, setLoaded] = useState(false);
  const [sync, setSync] = useState<SyncState>(fetcher ? "loading" : "local"), [pass, setPass] = useState(0);
  const [refused, setRefused] = useState<Record<string, number>>({});  // chats the account won't take, which must not hold up the others
  const latest = useRef(store), uploading = useRef(false), refreshing = useRef(false), lastRefresh = useRef(0), fetching = useRef<string | null>(null);
  latest.current = store;
  // Name for this browser's copy of a chat that was also changed on another device.
  const copyLabel = say(locale, "this device", "この端末");
  const storage = () => { try { return typeof window === "undefined" ? undefined : window.localStorage; } catch { return undefined; } };
  useEffect(() => { setStore(loadStore(storage(), userId)); setLoaded(true); }, [userId]);
  useEffect(() => { if (loaded) saveStore(storage(), userId, store); }, [store, loaded, userId]);

  // Bring in chats saved by this account on other devices: on opening, and when the page is shown again.
  const refresh = async () => {
    // Never merge a list taken while an upload is under way: a chat just saved could look deleted elsewhere.
    if (!fetcher || uploading.current || refreshing.current) return;
    lastRefresh.current = Date.now(); refreshing.current = true;
    const result = await listChats(fetcher).finally(() => { refreshing.current = false; });
    if (result.ok) { setStore(current => mergeServer(current, result.chats, copyLabel)); setSync("saved"); }
    else if (result.reason === "access") onAccessLost?.();
    else setSync("offline");
  };
  useEffect(() => {
    if (!loaded || !fetcher || !shown) return;
    void refresh();
    const again = () => { if (document.visibilityState === "visible" && Date.now() - lastRefresh.current > REFRESH_AFTER) void refresh(); };
    window.addEventListener("focus", again); document.addEventListener("visibilitychange", again);
    return () => { window.removeEventListener("focus", again); document.removeEventListener("visibilitychange", again); };
  }, [loaded, fetcher, userId, shown]);

  // Send changes to the account shortly after they happen; one upload at a time.
  useEffect(() => {
    if (!loaded || !fetcher || sync === "loading" || sync === "offline" || uploading.current || refreshing.current) return;
    if (!store.deleted?.length && !pendingUploads(store, refused).some(c => c.id !== busy)) return;
    const timer = window.setTimeout(async () => {
      if (refreshing.current) return;
      uploading.current = true;
      try {
        for (const id of latest.current.deleted ?? []) {
          const result = await deleteSaved(fetcher, id);
          if (!result.ok) { if (result.reason === "access") onAccessLost?.(); else setSync("offline"); return; }
          setStore(current => confirmDeleted(current, [id]));
        }
        for (const chat of pendingUploads(latest.current, refused)) {
          if (chat.id === busy) continue;
          const result = await saveChat(fetcher, chat);
          if (!result.ok) {
            if (result.reason === "access") { onAccessLost?.(); return; }
            if (result.reason === "too_many") { setSync("full"); return; }
            if (result.reason === "refused") { setRefused(current => ({ ...current, [chat.id]: chat.updated })); continue; }
            setSync("offline"); return;
          }
          if (result.saved) setStore(current => markSynced(current, chat.id, chat.updated, result.chat?.version));
          else if (result.conflict && result.chat) { const remote = result.chat; setStore(current => keepBoth(current, chat.id, remote, copyLabel)); }
          else {
            const newer = await getChat(fetcher, chat.id);
            if (!newer.ok) { setSync("offline"); return; }
            setStore(current => fillChat(current, newer.chat));
          }
        }
        setSync(state => state === "full" ? state : "saved");
      } finally { uploading.current = false; setPass(value => value + 1); } // picks up changes made meanwhile
    }, SYNC_DELAY);
    return () => window.clearTimeout(timer);
  }, [store, loaded, fetcher, sync, busy, pass, refused]);
  // While offline or full, try again now and then.
  useEffect(() => {
    if (!fetcher || (sync !== "offline" && sync !== "full")) return;
    const timer = window.setInterval(() => void refresh(), REFRESH_AFTER);
    return () => window.clearInterval(timer);
  }, [sync, fetcher]);

  useEffect(() => {
    if (!mine || !shown) return;
    let current = true;
    void mine.list().then(result => { if (current && result.ok) setOwn(result.value.datasets.filter(row => row.chat === true && row.status === "ready").map(({ id, name }) => ({ id, name }))); });
    return () => { current = false; };
  }, [mine, shown]);

  const stuck = store.chats.filter(c => isRefused(c, refused)).length;
  const active = store.chats.find(c => c.id === store.activeId) ?? null;
  // A chat saved on another device is fetched when opened.
  useEffect(() => {
    if (!fetcher || !active?.partial || fetching.current === active.id) return;
    const id = active.id; fetching.current = id; setTooNew(null);
    void getChat(fetcher, id).then(result => {
      fetching.current = null;
      if (result.ok) setStore(current => fillChat(current, result.chat));
      else if (result.status === 404) setStore(current => ({ ...current, chats: current.chats.filter(c => c.id !== id), activeId: current.activeId === id ? null : current.activeId }));
      else if (result.reason === "access") onAccessLost?.();
      else if (result.reason === "newer_format") setTooNew(id);
      else setSync("offline");
    });
  }, [active?.id, active?.partial, fetcher]);
  const messages = active?.messages ?? [];
  const follow = useFollow(end, `${store.activeId}:${messages.length}:${shown}`, messages[messages.length - 1]?.text);
  useEffect(() => () => abort.current?.abort(), []);
  // A question chosen on another page starts a new chat once saved chats have loaded, or waits in the box while an answer is being prepared.
  useEffect(() => {
    if (!starter || !loaded || !fetcher) return;
    onStarterUsed?.();
    if (busy) setDraft(now => now.trim() ? `${now}\n${starter}` : starter); else void send(starter, true);
  }, [starter, loaded]);

  const update = (id: string, change: (last: ChatMessage) => ChatMessage) => setStore(current => {
    const chat = current.chats.find(c => c.id === id); if (!chat || !chat.messages.length) return current;
    return setChatMessages(current, id, [...chat.messages.slice(0, -1), change(chat.messages[chat.messages.length - 1])]);
  });
  const send = async (text: string, fresh = false, from: ChatStore = store) => {
    const question = text.trim();
    const current = from.chats.find(c => c.id === from.activeId) ?? null;
    if (!question || busy || !fetcher || (!fresh && current?.partial)) return;
    let id = fresh ? null : from.activeId, base = from;
    const prior = (fresh || !current ? [] : current.messages).filter(m => m.status !== "error" && m.text.trim()).slice(-MAX_HISTORY).map(m => ({ role: m.role, text: m.text.slice(0, 8000) }));
    if (!id) { const [next, chat] = createChat(from); base = next; id = chat.id; }
    const chatId = id, existing = base.chats.find(c => c.id === chatId)!.messages;
    setDraft(now => now === text ? "" : now); setNotice(""); setBusy(chatId); setListOpen(false); setEstimate(null);
    setStore(setChatMessages({ ...base, activeId: chatId }, chatId, [...existing, { role: "user", text: question }, { role: "assistant", text: "", tools: [], status: "streaming" }]));
    const controller = new AbortController(); abort.current = controller;
    try {
      const response = await fetcher(PATH, { method: "POST", signal: controller.signal, headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ messages: [...prior, { role: "user", text: question.slice(0, 8000) }], locale }) });
      if (response.status === 401 || response.status === 403) { onAccessLost?.(); throw new Error("access"); }
      if (response.status === 429) {
        const refused = await response.json().catch(() => null) as { error?: { code?: string } } | null;
        const [english, japanese] = refused?.error?.code === "daily_limit" ? LIMIT_REACHED : TOO_FAST;
        update(chatId, last => ({ ...last, status: "error", text: say(locale, english, japanese) }));
        return;
      }
      if (!response.ok || !response.body) throw new Error("unavailable");
      for await (const event of readEvents(response.body)) {
        if (event.type === "estimate") setEstimate(parseEstimate(event, Date.now()));
        else if (event.type === "tool") update(chatId, last => ({ ...last, tools: [...(last.tools ?? []), { name: String(event.name), args: event.args as Record<string, unknown> }] }));
        else if (event.type === "text") update(chatId, last => ({ ...last, text: last.text + String(event.delta) }));
        else if (event.type === "done") update(chatId, last => ({ ...last, text: finished(String(event.answer || last.text), event.incomplete === true, locale), sources: (event.sources as Source[]) ?? [], figures: keepFigures(event.figures), status: "done" }));
        else if (event.type === "error") throw new Error("stream");
      }
      update(chatId, last => endReply(last, locale));
    } catch (error) {
      const stopped = (error as Error)?.name === "AbortError";
      update(chatId, last => ({ ...last, status: stopped && last.text ? "done" : "error",
        text: stopped ? last.text || say(locale, "Stopped.", "停止しました。") : say(locale, "The assistant could not answer just now. Please try again.", "現在回答できませんでした。もう一度お試しください。") }));
    } finally { setBusy(null); setEstimate(null); abort.current = null; }
  };
  /** Asks a failed question again in place: the failed question and reply are replaced by the new attempt. */
  const retry = (index: number) => {
    const chatId = store.activeId, question = messages[index - 1];
    if (!chatId || question?.role !== "user") return;
    void send(question.text, false, setChatMessages(store, chatId, messages.slice(0, index - 1)));
  };
  const open = (id: string | null) => { setStore(current => ({ ...current, activeId: id })); setConfirming(null); setEditing(null); setListOpen(false); setNotice(""); };
  const visible = sorted(store.chats.filter(c => !c.archived && (c.messages.length || c.partial))), archived = sorted(store.chats.filter(c => c.archived));
  const row = (chat: Chat) => <ChatRow key={chat.id} chat={chat} active={chat.id === store.activeId} locale={locale} disabled={busy === chat.id}
    editing={editing === chat.id} confirming={confirming === chat.id} onOpen={() => open(chat.id)}
    onStartRename={() => { setEditing(chat.id); setConfirming(null); }} onCancelRename={() => setEditing(null)} onBack={() => refocus(`chat-${chat.id}`)}
    onRename={title => { if (editing !== chat.id) return; setStore(current => renameChat(current, chat.id, title)); setEditing(null); }}
    onArchive={() => { refocus("chat-new"); setStore(current => archiveChat(current, chat.id, !chat.archived)); tell(chat.archived ? say(locale, "Chat restored.", "チャットを戻しました。") : say(locale, "Chat archived.", "チャットをアーカイブしました。")); }}
    onAskDelete={() => { setConfirming(chat.id); setEditing(null); }} onCancelDelete={() => setConfirming(null)}
    onDelete={() => { refocus("chat-new"); setStore(current => deleteChat(current, chat.id)); setConfirming(null); tell(say(locale, "Chat deleted.", "チャットを削除しました。")); }} />;

  return <div className={`assistant-shell${listOpen ? " list-open" : ""}`}>
    <aside ref={list} className="chat-list" {...(listOpen ? { role: "dialog", "aria-modal": true } : {})} aria-label={say(locale, "Your chats", "チャット一覧")}>
      <p className="sr-only" role="status">{notice}</p>
      <button type="button" id="chat-new" className="button secondary chat-new" onClick={() => open(null)} disabled={!fetcher}><Plus size={15} />{say(locale, "New chat", "新しいチャット")}</button>
      {visible.length ? <ul>{visible.map(row)}</ul> : <p className="chat-list-empty">{say(locale, "No chats yet.", "チャットはまだありません。")}</p>}
      {!!archived.length && <div className="chat-archived">
        <button type="button" className="chat-archived-toggle" aria-expanded={showArchived} onClick={() => setShowArchived(value => !value)}>
          {showArchived ? <ChevronDown size={14} /> : <ChevronRight size={14} />}{say(locale, `Archived (${archived.length})`, `アーカイブ（${archived.length}）`)}</button>
        {showArchived && <ul>{archived.map(row)}</ul>}
      </div>}
      <p className={`chat-list-note sync-${sync}`} role="status">{{
        local: say(locale, "Saved in this browser only.", "このブラウザにのみ保存されます。"),
        loading: say(locale, "Loading your saved chats…", "保存したチャットを読み込み中…"),
        saved: "",
        offline: say(locale, "Saved in this browser for now; your account will update when the connection returns.", "現在はこのブラウザに保存しています。接続が戻るとアカウントに保存されます。"),
        full: say(locale, "Your account holds the most chats it can. Delete some to save new ones.", "アカウントに保存できるチャット数の上限です。新しいチャットを保存するには削除してください。"),
      }[sync]}</p>
      {sync === "saved" && !!stuck && <p className="chat-list-note" role="status">{say(locale, `${stuck === 1 ? "1 chat" : `${stuck} chats`} couldn't be saved to your account and ${stuck === 1 ? "stays" : "stay"} in this browser only.`, `${stuck}件のチャットはアカウントに保存できず、このブラウザにのみ残っています。`)}</p>}
    </aside>
    {listOpen && <button type="button" className="chat-list-backdrop" tabIndex={-1} aria-label={say(locale, "Close chat list", "チャット一覧を閉じる")} onClick={() => setListOpen(false)} />}
    <section className="assistant" onScroll={follow} inert={listOpen} aria-labelledby="assistant-title">
    <h1 id="assistant-title" className="sr-only">{say(locale, "Ask OCEAN", "OCEANに質問")}</h1>
    <div className="assistant-bar">
      <button type="button" className="button subtle chat-list-toggle" aria-expanded={listOpen} onClick={() => setListOpen(value => !value)}><PanelLeft size={15} />{say(locale, "Chats", "チャット")}</button>
      {active?.archived && <span className="chat-archived-note">{say(locale, "Archived chat", "アーカイブ済みのチャット")}</span>}
    </div>
    {/* Busy while an answer streams, so screen readers read the finished answer once instead of every word and every tick of the time estimate. */}
    <div className="assistant-log" onScroll={follow} aria-live="polite" aria-busy={!!busy && busy === store.activeId}>
      {active?.partial && tooNew === active.id && <div className="assistant-error" role="alert"><p>{say(locale, "This chat was saved by a newer version of OCEAN. Reload the page to open it.", "このチャットは新しいバージョンのOCEANで保存されました。ページを再読み込みすると開けます。")}</p>
        <button type="button" className="button secondary" onClick={() => window.location.reload()}><RotateCcw size={14} aria-hidden="true" />{say(locale, "Reload", "再読み込み")}</button></div>}
      {active?.partial && tooNew !== active.id && <p className="assistant-thinking">{say(locale, "Opening this chat…", "チャットを開いています…")}</p>}
      {!messages.length && !active?.partial && <div className="assistant-empty">
        <h2>{say(locale, "Ask about Japan's coastal ocean data", "日本沿岸の海洋データについて質問")}</h2>
        <div className="assistant-examples">{EXAMPLES.map(example => <button key={example[0]} type="button" disabled={!fetcher || !!busy} onClick={() => void send(example[locale === "en" ? 0 : 1])}>{example[locale === "en" ? 0 : 1]}</button>)}</div>
      </div>}
      {messages.map((message, index) => message.role === "user"
        ? <div key={index} className="assistant-user"><span className="sr-only">{say(locale, "You", "あなた")}</span><p>{message.text}</p></div>
        : <article key={index} className={`assistant-answer ${message.status ?? ""}`}><span className="sr-only">OCEAN</span>
          {!!message.tools?.length && <details className="assistant-steps" open={message.status === "streaming"}>
            <summary>{say(locale, `Steps (${message.tools.length})`, `処理手順（${message.tools.length}）`)}</summary>
            <ol>{message.tools.map((tool, j) => <li key={j}>{toolLabel(tool.name, locale)}</li>)}</ol>
          </details>}
          <ReplyText message={message} locale={locale} waiting={<Thinking locale={locale} estimate={busy === store.activeId && index === messages.length - 1 ? estimate : null} />}>
            {index === messages.length - 1 && messages[index - 1]?.role === "user" && !busy && !active?.archived && !LIMIT_REACHED.includes(message.text as never) && <button type="button" className="button secondary" onClick={() => retry(index)}><RotateCcw size={14} aria-hidden="true" />{say(locale, "Try again", "もう一度試す")}</button>}</ReplyText>
          {message.status !== "error" && <AnswerFigures figures={parseFigures(message.figures)} later={laterFigures(message.figures)} locale={locale} />}
          {!!message.sources?.length && <AnswerSources sources={message.sources} locale={locale} />}
        </article>)}
      <div ref={end} />
    </div>
    <form className="assistant-composer" onSubmit={event => { event.preventDefault(); void send(draft); }}>
      <textarea aria-label={say(locale, "Your question", "質問")} value={draft} maxLength={8000} rows={2} disabled={!fetcher || !!active?.partial}
        placeholder={fetcher ? say(locale, "Ask a question about the data…", "データについて質問…") : say(locale, "The assistant is available on the signed-in beta.", "アシスタントはサインインしたベータ版で利用できます。")}
        onChange={event => setDraft(event.target.value)}
        onKeyDown={event => { if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); void send(draft); } }} />
      <div className="assistant-actions">
        <button type="button" className="button subtle" onClick={() => open(null)} disabled={!messages.length}><Plus size={15} />{say(locale, "New chat", "新しいチャット")}</button>
        {busy ? <button type="button" className="button secondary" onClick={() => abort.current?.abort()}><Square size={14} />{say(locale, "Stop", "停止")}</button>
          : <button type="submit" className="button primary" disabled={!draft.trim() || !fetcher}><ArrowUp size={15} />{say(locale, "Ask", "質問する")}</button>}
      </div>
      <OwnInUse datasets={own} locale={locale} />
      <p className="assistant-note">{notice || say(locale, "Answers are drawn from the data by an AI model and are not scientifically reviewed. Check the sources.", "回答はAIモデルがデータから作成したもので、科学的なレビューは受けていません。出典を確認してください。")}</p>
    </form>
    </section>
  </div>;
}
