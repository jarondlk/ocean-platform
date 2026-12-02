/** Saved chats for the data assistant, kept in this browser per signed-in user.
 *
 * Pure functions over a plain store so they can be tested without a browser.
 * Earlier builds saved one chat under `ocean.assistant.v1.<user>:<permission
 * revision>`; that key changed whenever the revision did, so those chats are
 * imported once as separate saved chats.
 */
export type StoredTool = { name: string; args?: Record<string, unknown> };
export type StoredSource = { name: string; url: string | null };
export type StoredMessage = { role: "user" | "assistant"; text: string; tools?: StoredTool[]; sources?: StoredSource[]; status?: "streaming" | "done" | "error" };
export type Chat = { id: string; title: string; created: number; updated: number; archived: boolean; messages: StoredMessage[] };
export type ChatStore = { version: 2; activeId: string | null; chats: Chat[] };
export type KeyValueStorage = { getItem(key: string): string | null; setItem(key: string, value: string): void; removeItem(key: string): void; readonly length: number; key(index: number): string | null };

export const MAX_CHATS = 100, MAX_MESSAGES = 60, MAX_TITLE = 80;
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
  return { id: c.id, title: typeof c.title === "string" ? c.title.slice(0, MAX_TITLE) : titleFrom(messages), created,
    updated: Number(c.updated) || created, archived: c.archived === true, messages };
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
      store = { version: 2, chats, activeId: chats.some(c => c.id === value.activeId) ? value.activeId : null };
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

/** Saves the store; on a full browser store, drops the oldest archived then oldest chats. Returns false if nothing could be saved. */
export function saveStore(storage: KeyValueStorage | undefined, userId: string, store: ChatStore): boolean {
  if (!storage) return false;
  let chats = sorted(store.chats).slice(0, MAX_CHATS).map(c => ({ ...c, messages: c.messages.filter(m => m.status !== "streaming").slice(-MAX_MESSAGES) }));
  for (;;) {
    try { storage.setItem(storeKey(userId), JSON.stringify({ ...store, chats })); return true; }
    catch {
      if (!chats.length) return false;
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

export function renameChat(store: ChatStore, id: string, title: string): ChatStore {
  const clean = title.replace(/\s+/g, " ").trim().slice(0, MAX_TITLE);
  return updateChat(store, id, c => ({ ...c, title: clean || titleFrom(c.messages) }));
}

export function archiveChat(store: ChatStore, id: string, archived: boolean): ChatStore {
  const next = updateChat(store, id, c => ({ ...c, archived }));
  return archived && store.activeId === id ? { ...next, activeId: null } : next;
}

export function deleteChat(store: ChatStore, id: string): ChatStore {
  return { ...store, chats: store.chats.filter(c => c.id !== id), activeId: store.activeId === id ? null : store.activeId };
}

/** Empty chats are not worth keeping in the list once the user moves away. */
export function pruneEmpty(store: ChatStore): ChatStore {
  return { ...store, chats: store.chats.filter(c => c.messages.length || c.id === store.activeId) };
}
