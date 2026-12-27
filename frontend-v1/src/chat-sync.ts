/** Calls to the account's saved-chat service. Each returns a plain result; none throws. */
import { CHAT_FORMAT, MAX_MESSAGES, VERSION, type Chat, type ChatSummary, type StoredMessage } from "./chat-store";
import { withinBudget } from "./answer-figures.ts";

type Fetcher = (path: string, init?: RequestInit) => Promise<Response>;
const BASE = "/research/assistant/chats/";
export type SyncFailure = "access" | "unavailable" | "too_many" | "refused" | "newer_format";

async function call(fetcher: Fetcher, name: string, body: unknown): Promise<{ ok: true; value: any } | { ok: false; reason: SyncFailure; status: number }> {
  let response: Response;
  try {
    response = await fetcher(BASE + name, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch { return { ok: false, reason: "unavailable", status: 0 }; }
  if (response.ok) {
    try { return { ok: true, value: await response.json() }; } catch { return { ok: false, reason: "unavailable", status: response.status }; }
  }
  let code = "";
  try { code = (await response.json())?.error?.code ?? ""; } catch { /* no body */ }
  const reason: SyncFailure = response.status === 401 || response.status === 403 ? "access"
    : code === "too_many_chats" ? "too_many" : response.status === 413 || response.status === 422 ? "refused" : "unavailable";
  return { ok: false, reason, status: response.status };
}

const summary = (value: any): ChatSummary | null =>
  value && typeof value.id === "string" && Number.isFinite(value.updated) && Number.isFinite(value.created)
    ? { id: value.id, title: String(value.title ?? ""), created: value.created, updated: value.updated, archived: value.archived === true,
        ...(typeof value.version === "string" && VERSION.test(value.version) ? { version: value.version } : {}) } : null;

export async function listChats(fetcher: Fetcher) {
  const result = await call(fetcher, "list", {});
  if (!result.ok) return result;
  const chats = Array.isArray(result.value?.chats) ? result.value.chats.map(summary).filter(Boolean) as ChatSummary[] : null;
  return chats ? { ok: true as const, chats } : { ok: false as const, reason: "unavailable" as const, status: 200 };
}

export async function getChat(fetcher: Fetcher, id: string) {
  const result = await call(fetcher, "get", { id });
  if (!result.ok) return result;
  const chat = summary(result.value?.chat);
  // Saved by a newer page: showing it here could drop parts of it, and a later save would lose them.
  if (chat && Number(result.value.chat.format ?? 1) > CHAT_FORMAT) return { ok: false as const, reason: "newer_format" as const, status: 200 };
  return chat ? { ok: true as const, chat: { ...chat, messages: (result.value.chat.messages ?? []) as StoredMessage[] } }
    : { ok: false as const, reason: "unavailable" as const, status: 200 };
}

/** Upload one chat, its latest messages if it has more than the account takes. `refused`: the account won't take this chat as it is,
 * while others can still be saved. `saved: false` means the account has a newer copy; with `conflict`, a copy
 * changed elsewhere since this one was based on it. `base` is sent only once the account has
 * given this chat a version, so a page newer than the API never sends a field it would refuse. */
export async function saveChat(fetcher: Fetcher, chat: Chat) {
  const messages = withinBudget(chat.messages.filter(m => m.status !== "streaming").slice(-MAX_MESSAGES).map(({ role, text, tools, sources, figures, status }) => ({
    role, text, ...(tools ? { tools } : {}), ...(sources ? { sources } : {}), ...(figures?.length ? { figures } : {}), ...(status ? { status } : {}) })));
  const result = await call(fetcher, "save", { id: chat.id, title: chat.title, archived: chat.archived, created: chat.created, updated: chat.updated, messages,
    ...(chat.version ? { base: chat.version } : {}) });
  if (!result.ok) return result;
  return { ok: true as const, saved: result.value?.saved === true, conflict: result.value?.conflict === true, chat: summary(result.value?.chat) };
}

export async function deleteSaved(fetcher: Fetcher, id: string) {
  const result = await call(fetcher, "delete", { id });
  return result.ok ? { ok: true as const } : result;
}
