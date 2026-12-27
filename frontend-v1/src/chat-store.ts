/** Saved chats for the data assistant, per signed-in user.
 *
 * The account keeps every chat on the server; this browser keeps a copy so the
 * list opens instantly and survives a lost connection. `synced` is the
 * `updated` time the server last confirmed; a chat with `partial` has only its
 * name in this browser and its messages are fetched when opened. `version` is
 * the server's hash of the copy this browser's chat is based on; a save sends it
 * so the server applies the save only if nobody changed the chat since. When
 * both changed, this browser's copy is kept as a new chat: nothing is lost.
 *
 * Pure functions over a plain store so they can be tested without a browser.
 * Earlier builds saved one chat under `ocean.assistant.v1.<user>:<permission
 * revision>`; that key changed whenever the revision did, so those chats are
 * imported once as separate saved chats.
 */
import type { StoredFigure } from "./answer-figures";

export type StoredTool = { name: string; args?: Record<string, unknown> };
export type StoredSource = { name: string; url: string | null; id?: string };
export type StoredMessage = { role: "user" | "assistant"; text: string; tools?: StoredTool[]; sources?: StoredSource[]; figures?: StoredFigure[]; status?: "streaming" | "done" | "error" };
export type Chat = { id: string; title: string; created: number; updated: number; archived: boolean; messages: StoredMessage[]; synced?: number; partial?: boolean; version?: string };
/** `deleted` holds chats deleted here that the server has not yet confirmed. */
export type ChatStore = { version: 2; activeId: string | null; chats: Chat[]; deleted?: string[] };
export type ChatSummary = { id: string; title: string; created: number; updated: number; archived: boolean; version?: string };
/** The newest message format this page can show. The account says which format a chat is in; a later one needs a newer page. */
export const CHAT_FORMAT = 1;
export const VERSION = /^[0-9a-f]{16}$/;
export type KeyValueStorage = { getItem(key: string): string | null; setItem(key: string, value: string): void; removeItem(key: string): void; readonly length: number; key(index: number): string | null };

export const MAX_CHATS = 200, MAX_MESSAGES = 60, MAX_TITLE = 80;
const PREFIX = "ocean.assistant.v2.", LEGACY = "ocean.assistant.v1.";
export const storeKey = (userId: string) => PREFIX + userId;
export const emptyStore = (): ChatStore => ({ version: 2, activeId: null, chats: [] });

let counter = 0;
export function newId(now = Date.now()): string {
  const random = typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID().slice(0, 8) : Math.random().toString(36).slice(2, 10);
  return `c${now.toString(36)}${(counter++).toString(36)}${random}`;
}

/** A short title from the first question. */
export function titleFrom(messages: StoredMessage[]): string {
  const first = messages.find(m => m.role === "user" && m.text.trim())?.text.replace(/\s+/g, " ").trim() ?? "";
  return first.length > 60 ? first.slice(0, 59).trimEnd() + "…" : first;
}

function messagesFrom(value: unknown): StoredMessage[] {
  if (!Array.isArray(value)) return [];
  return value.filter(m => m && (m.role === "user" || m.role === "assistant") && typeof m.text === "string")
    .map(m => ({ ...m, status: m.status === "streaming" ? (m.text ? "done" : "error") : m.status }))
    .slice(-MAX_MESSAGES);
}

function chatFrom(value: unknown): Chat | null {
  if (!value || typeof value !== "object") return null;
  const c = value as Record<string, unknown>;
  if (typeof c.id !== "string" || !c.id) return null;
  const messages = messagesFrom(c.messages), created = Number(c.created) || 0;
  const synced = Number(c.synced), partial = c.partial === true && !messages.length;
  const version = typeof c.version === "string" && VERSION.test(c.version) ? c.version : undefined;
  return { id: c.id, title: typeof c.title === "string" ? c.title.slice(0, MAX_TITLE) : titleFrom(messages), created,
    updated: Number(c.updated) || created, archived: c.archived === true, messages,
    ...(Number.isFinite(synced) && synced > 0 ? { synced } : {}), ...(partial ? { partial } : {}), ...(version ? { version } : {}) };
}

/** Chats for the list: newest activity first. */
export const sorted = (chats: Chat[]) => [...chats].sort((a, b) => b.updated - a.updated || b.created - a.created);

export function loadStore(storage: KeyValueStorage | undefined, userId: string, now = Date.now()): ChatStore {
  if (!storage) return emptyStore();
  let store = emptyStore();
  try {
    const raw = storage.getItem(storeKey(userId));
    if (raw) {
      const value = JSON.parse(raw);
      const chats = Array.isArray(value?.chats) ? value.chats.map(chatFrom).filter(Boolean) as Chat[] : [];
      const deleted = Array.isArray(value?.deleted) ? value.deleted.filter((id: unknown) => typeof id === "string").slice(-MAX_CHATS) : [];
      store = { version: 2, chats, activeId: chats.some(c => c.id === value.activeId) ? value.activeId : null, ...(deleted.length ? { deleted } : {}) };
    }
  } catch { store = emptyStore(); }
  // Import chats saved by earlier builds, once.
  const legacy: string[] = [];
  try { for (let i = 0; i < storage.length; i++) { const key = storage.key(i); if (key?.startsWith(LEGACY + userId + ":")) legacy.push(key); } } catch { /* storage is optional */ }
  if (legacy.length) {
    const seen = new Set(store.chats.map(c => JSON.stringify(c.messages.map(m => m.text))));
    for (const key of legacy) {
      let messages: StoredMessage[] = [];
      try { messages = messagesFrom(JSON.parse(storage.getItem(key) ?? "[]")); } catch { /* skip unreadable */ }
      const fingerprint = JSON.stringify(messages.map(m => m.text));
      if (messages.length && !seen.has(fingerprint)) {
        seen.add(fingerprint);
        store.chats.push({ id: newId(now), title: titleFrom(messages), created: now, updated: now - store.chats.length, archived: false, messages });
      }
    }
    if (saveStore(storage, userId, store)) for (const key of legacy) try { storage.removeItem(key); } catch { /* keep */ }
  }
  return store;
}

/** Saves the store. On a full browser store it first forgets this browser's copy of
 * messages the account already holds (oldest first; they are fetched again when
 * opened), then drops the oldest archived and then oldest chats. Returns false if nothing could be saved. */
export function saveStore(storage: KeyValueStorage | undefined, userId: string, store: ChatStore): boolean {
  if (!storage) return false;
  let chats = sorted(store.chats).slice(0, MAX_CHATS).map(c => ({ ...c, messages: c.messages.filter(m => m.status !== "streaming").slice(-MAX_MESSAGES) }));
  for (;;) {
    try { storage.setItem(storeKey(userId), JSON.stringify({ ...store, chats })); return true; }
    catch {
      if (!chats.length) return false;
      const held = chats.map((c, i) => [c, i] as const).filter(([c]) => isSynced(c) && c.messages.length && c.id !== store.activeId).pop();
      if (held) { chats = chats.map((c, i) => i === held[1] ? { ...c, messages: [], partial: true } : c); continue; }
      const archived = chats.map((c, i) => [c, i] as const).filter(([c]) => c.archived).pop();
      chats = chats.filter((_, i) => i !== (archived ? archived[1] : chats.length - 1));
    }
  }
}

export function createChat(store: ChatStore, now = Date.now()): [ChatStore, Chat] {
  const chat: Chat = { id: newId(now), title: "", created: now, updated: now, archived: false, messages: [] };
  return [{ ...store, activeId: chat.id, chats: [chat, ...store.chats] }, chat];
}

export function updateChat(store: ChatStore, id: string, change: (chat: Chat) => Chat): ChatStore {
  return { ...store, chats: store.chats.map(c => c.id === id ? change(c) : c) };
}

/** Replace a chat's messages; sets the title from the first question if it has none. */
export function setMessages(store: ChatStore, id: string, messages: StoredMessage[], now = Date.now()): ChatStore {
  return updateChat(store, id, c => ({ ...c, messages, updated: now, title: c.title || titleFrom(messages) }));
}

/** A change the account should keep: later than both the last change and the last sync, so it wins over older copies. */
const touch = (c: Chat, now: number) => Math.max(now, c.updated + 1, (c.synced ?? 0) + 1);

export function renameChat(store: ChatStore, id: string, title: string, now = Date.now()): ChatStore {
  const clean = title.replace(/\s+/g, " ").trim().slice(0, MAX_TITLE);
  return updateChat(store, id, c => {
    const next = clean || titleFrom(c.messages);
    return next === c.title ? c : { ...c, title: next, updated: touch(c, now) };
  });
}

export function archiveChat(store: ChatStore, id: string, archived: boolean, now = Date.now()): ChatStore {
  const next = updateChat(store, id, c => c.archived === archived ? c : { ...c, archived, updated: touch(c, now) });
  return archived && store.activeId === id ? { ...next, activeId: null } : next;
}

export function deleteChat(store: ChatStore, id: string): ChatStore {
  return { ...store, chats: store.chats.filter(c => c.id !== id), activeId: store.activeId === id ? null : store.activeId,
    deleted: [...(store.deleted ?? []).filter(d => d !== id), id] };
}

/** Empty chats are not worth keeping in the list once the user moves away. */
export function pruneEmpty(store: ChatStore): ChatStore {
  return { ...store, chats: store.chats.filter(c => c.messages.length || c.partial || c.id === store.activeId) };
}

// ---- Keeping the account's copy in step ----

export const isSynced = (c: Chat) => c.synced !== undefined && c.synced >= c.updated;

/** Chats the account won't take as they are now, by the time of their last change; tried again after another change or a reload. */
export type Refused = Readonly<Record<string, number>>;
export const isRefused = (c: Chat, refused: Refused) => !isSynced(c) && refused[c.id] === c.updated;

/** Chats changed here that the account does not have yet (never an empty or half-loaded chat). */
export const pendingUploads = (store: ChatStore, refused: Refused = {}) =>
  store.chats.filter(c => !c.partial && !isRefused(c, refused) && c.messages.length && !isSynced(c) && !c.messages.some(m => m.status === "streaming"));

/** Merge the account's chat list into this browser's copy.
 *
 * - A chat only the account has, or changed later elsewhere, is listed here and
 *   its messages are fetched when opened.
 * - A chat changed later here keeps this browser's copy, to be uploaded.
 * - A chat the account had but no longer lists was deleted on another device and
 *   is removed here, unless it was changed here since.
 * - A chat deleted here and not yet confirmed is not brought back.
 * - A chat changed both here (not yet uploaded) and later elsewhere keeps this
 *   browser's copy as a new chat named with `copyLabel`, and takes the account's copy.
 */
export function mergeServer(store: ChatStore, server: ChatSummary[], copyLabel = "copy", now = Date.now()): ChatStore {
  const deleted = new Set(store.deleted ?? []), listed = new Map(server.map(s => [s.id, s]));
  const chats: Chat[] = [];
  for (const local of store.chats) {
    const remote = listed.get(local.id);
    if (!remote) { if (local.synced === undefined || local.updated > local.synced) chats.push(local); continue; }
    listed.delete(local.id);
    if (remote.updated > local.updated) {
      if (changedHere(local)) chats.push(copyOf(local, copyLabel, now));
      chats.push({ ...local, ...remote, messages: [], partial: true, synced: remote.updated });
    } else if (remote.updated === local.updated) chats.push({ ...local, synced: remote.updated, ...(remote.version ? { version: remote.version } : {}) });
    else chats.push(local);
  }
  for (const remote of listed.values()) if (!deleted.has(remote.id)) chats.push({ ...remote, messages: [], partial: true, synced: remote.updated });
  return { ...store, chats, activeId: chats.some(c => c.id === store.activeId) ? store.activeId : null };
}

/** The account confirmed a save: remember it unless the chat changed again meanwhile.
 * `version` is the account's copy after this save; later changes here build on it. */
export const markSynced = (store: ChatStore, id: string, updated: number, version?: string): ChatStore =>
  updateChat(store, id, c => ({ ...c, synced: Math.max(c.synced ?? 0, updated), ...(version ? { version } : {}) }));

/** Changes made here that the account does not have yet. */
const changedHere = (c: Chat) => !c.partial && c.messages.length > 0 && !isSynced(c);

/** This browser's copy as a new, unsaved chat. */
function copyOf(c: Chat, label: string, now: number): Chat {
  const base = c.title || titleFrom(c.messages), suffix = ` (${label})`;
  const { synced: _s, version: _v, partial: _p, ...rest } = c;
  return { ...rest, id: newId(now), title: base.slice(0, MAX_TITLE - suffix.length) + suffix, updated: Math.max(now, c.updated) };
}

/** The account refused a save because the chat changed elsewhere since this copy was taken.
 * Keep this browser's copy as a new chat (opened if it was open) and take the account's copy,
 * whose messages are fetched when opened. */
export function keepBoth(store: ChatStore, id: string, remote: ChatSummary, copyLabel: string, now = Date.now()): ChatStore {
  const local = store.chats.find(c => c.id === id);
  if (!local) return store;
  const copy = copyOf(local, copyLabel, now);
  const chats = store.chats.flatMap(c => c.id !== id ? [c] : [copy, { ...c, ...remote, messages: [], partial: true, synced: remote.updated }]);
  return { ...store, chats, activeId: store.activeId === id ? copy.id : store.activeId };
}

/** Messages fetched from the account for a chat listed here; ignored if this browser changed it since. */
export function fillChat(store: ChatStore, chat: ChatSummary & { messages: StoredMessage[] }): ChatStore {
  return updateChat(store, chat.id, c => c.updated > chat.updated && !c.partial ? c
    : { ...c, ...chat, messages: messagesFrom(chat.messages), partial: false, synced: chat.updated });
}

/** The account confirmed these deletions. */
export const confirmDeleted = (store: ChatStore, ids: string[]): ChatStore => {
  const left = (store.deleted ?? []).filter(id => !ids.includes(id));
  const { deleted: _, ...rest } = store;
  return left.length ? { ...rest, deleted: left } : rest;
};
