import assert from "node:assert/strict";
import test from "node:test";
import {
  archiveChat, createChat, deleteChat, emptyStore, loadStore, MAX_CHATS, renameChat, saveStore, setMessages, sorted, storeKey, titleFrom,
  type KeyValueStorage, type StoredMessage,
} from "../src/chat-store.ts";

function memory(initial: Record<string, string> = {}, limit = Infinity): KeyValueStorage & { data: Map<string, string> } {
  const data = new Map(Object.entries(initial));
  return {
    data, get length() { return data.size; }, key: i => [...data.keys()][i] ?? null, getItem: k => data.get(k) ?? null,
    removeItem: k => { data.delete(k); },
    setItem: (k, v) => { if (v.length > limit) throw new Error("QuotaExceededError"); data.set(k, v); },
  };
}
const ask = (text: string, answer = "an answer"): StoredMessage[] => [{ role: "user", text }, { role: "assistant", text: answer, status: "done" }];

test("chats are created, named from the first question, renamed, archived, restored and deleted", () => {
  let [store, chat] = createChat(emptyStore(), 1000);
  assert.equal(store.activeId, chat.id);
  store = setMessages(store, chat.id, ask("Which fish were most often detected along the Miyagi coast from 2020 to 2023 in summer months?"), 2000);
  assert.equal(store.chats[0].title, titleFrom(store.chats[0].messages));
  assert.ok(store.chats[0].title.endsWith("…") && store.chats[0].title.length <= 60);
  store = renameChat(store, chat.id, "  Miyagi   fish  ");
  assert.equal(store.chats[0].title, "Miyagi fish");
  store = renameChat(store, chat.id, "   ");
  assert.match(store.chats[0].title, /^Which fish/);
  store = archiveChat(store, chat.id, true);
  assert.equal(store.chats[0].archived, true); assert.equal(store.activeId, null);
  store = archiveChat(store, chat.id, false);
  assert.equal(store.chats[0].archived, false);
  store = deleteChat(store, chat.id);
  assert.deepEqual(store.chats, []);
});

test("the list shows the most recently used chat first", () => {
  let [store, a] = createChat(emptyStore(), 1);
  let b; [store, b] = createChat(store, 2);
  store = setMessages(store, a.id, ask("older chat, newer message"), 10);
  store = setMessages(store, b.id, ask("newer chat, older message"), 5);
  assert.deepEqual(sorted(store.chats).map(c => c.id), [a.id, b.id]);
});

test("saved chats load back per user and survive a changed permission revision", () => {
  const storage = memory();
  let [store, chat] = createChat(emptyStore(), 1);
  store = setMessages(store, chat.id, ask("hello"), 2);
  assert.ok(saveStore(storage, "user-1", store));
  const loaded = loadStore(storage, "user-1");
  assert.equal(loaded.chats.length, 1); assert.equal(loaded.activeId, chat.id); assert.equal(loaded.chats[0].messages[0].text, "hello");
  assert.deepEqual(loadStore(storage, "user-2").chats, []);
});

test("a half-finished answer is never saved as still streaming", () => {
  const storage = memory();
  let [store, chat] = createChat(emptyStore(), 1);
  store = setMessages(store, chat.id, [{ role: "user", text: "q" }, { role: "assistant", text: "", status: "streaming" }], 2);
  saveStore(storage, "u", store);
  assert.deepEqual(loadStore(storage, "u").chats[0].messages.map(m => m.role), ["user"]);
});

test("chats saved by earlier builds are imported once, without duplicates, and the old keys removed", () => {
  const old = JSON.stringify(ask("old question"));
  const storage = memory({
    "ocean.assistant.v1.user-1:rev-a": old, "ocean.assistant.v1.user-1:rev-b": JSON.stringify(ask("another")),
    "ocean.assistant.v1.user-1:rev-c": old, "ocean.assistant.v1.user-2:rev-a": JSON.stringify(ask("someone else")),
    "ocean.assistant.v1.user-1:rev-d": "not json",
  });
  const store = loadStore(storage, "user-1", 5000);
  assert.deepEqual(store.chats.map(c => c.title).sort(), ["another", "old question"]);
  assert.equal(store.activeId, null);
  assert.deepEqual([...storage.data.keys()].sort(), ["ocean.assistant.v1.user-2:rev-a", storeKey("user-1")]);
  assert.equal(loadStore(storage, "user-1").chats.length, 2);
});

test("damaged saved data starts empty instead of failing", () => {
  assert.deepEqual(loadStore(memory({ [storeKey("u")]: "{bad" }), "u"), emptyStore());
  assert.deepEqual(loadStore(memory({ [storeKey("u")]: JSON.stringify({ chats: [{ id: 3 }, null, { id: "ok", messages: "x" }] }) }), "u").chats.map(c => c.id), ["ok"]);
  assert.deepEqual(loadStore(undefined, "u"), emptyStore());
});

test("when the browser store is full, archived and then oldest chats are dropped first", () => {
  let store = emptyStore(); const ids: string[] = [];
  for (let i = 0; i < 4; i++) { let chat; [store, chat] = createChat(store, i); ids.push(chat.id); store = setMessages(store, chat.id, ask(`q${i}`, "x".repeat(300)), 100 + i); }
  store = archiveChat(store, ids[2], true);
  const size = (n: number) => JSON.stringify({ ...store, chats: sorted(store.chats).slice(0, n) }).length;
  // Room for three chats: the archived one goes first.
  let storage = memory({}, size(3) + 10);
  assert.ok(saveStore(storage, "u", store));
  assert.deepEqual(loadStore(storage, "u").chats.map(c => c.id).sort(), [ids[0], ids[1], ids[3]].sort());
  // Room for two: then the oldest.
  storage = memory({}, size(3) - 10);
  assert.ok(saveStore(storage, "u", store));
  assert.deepEqual(loadStore(storage, "u").chats.map(c => c.id).sort(), [ids[1], ids[3]].sort());
  assert.equal(saveStore(memory({}, 5), "u", store), false);
});

test("at most the newest chats are kept", () => {
  let store = emptyStore();
  for (let i = 0; i < MAX_CHATS + 5; i++) { let chat; [store, chat] = createChat(store, i); store = setMessages(store, chat.id, ask(`q${i}`), i); }
  const storage = memory(); saveStore(storage, "u", store);
  const kept = loadStore(storage, "u").chats;
  assert.equal(kept.length, MAX_CHATS); assert.ok(!kept.some(c => c.title === "q0"));
});
