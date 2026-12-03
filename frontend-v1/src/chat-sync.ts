/** Calls to the account's saved-chat service. Each returns a plain result; none throws. */
import type { Chat, ChatSummary, StoredMessage } from "./chat-store";
import { withinBudget } from "./answer-figures.ts";

type Fetcher = (path: string, init?: RequestInit) => Promise<Response>;
const BASE = "/research/assistant/chats/";
export type SyncFailure = "access" | "unavailable" | "too_many" | "too_large";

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
    : code === "too_many_chats" ? "too_many" : response.status === 413 ? "too_large" : "unavailable";
  return { ok: false, reason, status: response.status };
}

const summary = (value: any): ChatSummary | null =>
  value && typeof value.id === "string" && Number.isFinite(value.updated) && Number.isFinite(value.created)
    ? { id: value.id, title: String(value.title ?? ""), created: value.created, updated: value.updated, archived: value.archived === true } : null;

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
  return chat ? { ok: true as const, chat: { ...chat, messages: (result.value.chat.messages ?? []) as StoredMessage[] } }
    : { ok: false as const, reason: "unavailable" as const, status: 200 };
}

/** Upload one chat. `saved: false` means the account has a newer copy. */
export async function saveChat(fetcher: Fetcher, chat: Chat) {
  const messages = withinBudget(chat.messages.filter(m => m.status !== "streaming").map(({ role, text, tools, sources, figures, status }) => ({
    role, text, ...(tools ? { tools } : {}), ...(sources ? { sources } : {}), ...(figures?.length ? { figures } : {}), ...(status ? { status } : {}) })));
  const result = await call(fetcher, "save", { id: chat.id, title: chat.title, archived: chat.archived, created: chat.created, updated: chat.updated, messages });
  if (!result.ok) return result;
  return { ok: true as const, saved: result.value?.saved === true, chat: summary(result.value?.chat) };
}

export async function deleteSaved(fetcher: Fetcher, id: string) {
  const result = await call(fetcher, "delete", { id });
  return result.ok ? { ok: true as const } : result;
}
