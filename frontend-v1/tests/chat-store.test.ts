import assert from "node:assert/strict";
import test from "node:test";
import {
  archiveChat, confirmDeleted, createChat, deleteChat, emptyStore, fillChat, isRefused, isSynced, keepBoth, loadStore, markSynced, MAX_CHATS, mergeServer,
  pendingUploads, renameChat, saveStore, setMessages, sorted, storeKey, titleFrom,
  type ChatStore, type KeyValueStorage, type StoredMessage,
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

test("a chat the account won't take stays here and doesn't hold up the others", () => {
  let [store, first] = createChat(emptyStore(), 1); store = setMessages(store, first.id, ask("One"), 5);
  let second; [store, second] = createChat(store, 6); store = setMessages(store, second.id, ask("Two"), 7);
  const refused = { [first.id]: 5 };
  assert.deepEqual(pendingUploads(store, refused).map(c => c.id), [second.id]);
  const after = mergeServer(store, []); // the account doesn't list it, but it wasn't deleted elsewhere
  assert.ok(after.chats.some(c => c.id === first.id && c.messages.length === 2 && isRefused(c, refused)));
  const changed = setMessages(store, first.id, ask("One, shorter"), 9); // a change is tried again
  assert.deepEqual(pendingUploads(changed, refused).map(c => c.id).sort(), [first.id, second.id].sort());
});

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

const summary = (id: string, updated: number, title = id) => ({ id, title, created: 1, updated, archived: false });
function withChat(store: ChatStore, updated: number, text = "q"): [ChatStore, string] {
  const [next, chat] = createChat(store, 1);
  return [setMessages(next, chat.id, ask(text), updated), chat.id];
}

test("a new chat is uploaded once, and is then in step with the account", () => {
  let [store, id] = withChat(emptyStore(), 10);
  assert.deepEqual(pendingUploads(store).map(c => c.id), [id]);
  store = markSynced(store, id, 10);
  assert.ok(isSynced(store.chats[0])); assert.deepEqual(pendingUploads(store), []);
  // Renaming or archiving is a change the account must also get, even within the same millisecond.
  store = renameChat(store, id, "Named", 10);
  assert.ok(store.chats[0].updated > 10); assert.deepEqual(pendingUploads(store).map(c => c.id), [id]);
  store = markSynced(store, id, store.chats[0].updated);
  store = archiveChat(store, id, true, 5);
  assert.deepEqual(pendingUploads(store).map(c => c.id), [id]);
  // Renaming to the same name is not a change.
  store = markSynced(store, id, store.chats[0].updated);
  assert.equal(renameChat(store, id, "Named").chats[0].updated, store.chats[0].updated);
});

test("an answer still streaming, an empty chat or a chat not yet loaded is never uploaded", () => {
  let [store, id] = withChat(emptyStore(), 10);
  store = setMessages(store, id, [{ role: "user", text: "q" }, { role: "assistant", text: "", status: "streaming" }], 11);
  let empty; [store, empty] = createChat(store, 12);
  store = mergeServer(store, [summary("cfromphone", 50)]);
  assert.deepEqual(pendingUploads(store), []);
  assert.ok(empty);
});

test("chats saved on another device are listed, then fetched when opened", () => {
  let [store, mine] = withChat(emptyStore(), 10);
  store = mergeServer(store, [summary("cfromphone", 50, "Phone chat")]);
  const phone = store.chats.find(c => c.id === "cfromphone")!;
  assert.equal(phone.partial, true); assert.equal(phone.title, "Phone chat"); assert.deepEqual(phone.messages, []);
  assert.deepEqual(pendingUploads(store).map(c => c.id), [mine]);
  store = fillChat(store, { ...summary("cfromphone", 50, "Phone chat"), messages: ask("from my phone") });
  const opened = store.chats.find(c => c.id === "cfromphone")!;
  assert.equal(opened.partial, false); assert.equal(opened.messages[0].text, "from my phone"); assert.ok(isSynced(opened));
});

test("the newer copy wins in both directions", () => {
  let [store, id] = withChat(emptyStore(), 10, "here");
  store = markSynced(store, id, 10);
  // Changed later on another device: the list shows the newer name and the messages are fetched again.
  let merged = mergeServer(store, [{ ...summary(id, 20, "Renamed elsewhere") }]);
  assert.equal(merged.chats[0].title, "Renamed elsewhere"); assert.equal(merged.chats[0].partial, true);
  // Changed later here: this browser's copy is kept and uploaded.
  store = setMessages(store, id, ask("here, later"), 30);
  merged = mergeServer(store, [summary(id, 20)]);
  assert.equal(merged.chats[0].messages[0].text, "here, later"); assert.deepEqual(pendingUploads(merged).map(c => c.id), [id]);
  // A fetched copy older than this browser's own change is ignored.
  assert.equal(fillChat(store, { ...summary(id, 20), messages: ask("old") }).chats[0].messages[0].text, "here, later");
});

test("a chat deleted on another device goes, unless it was changed here since", () => {
  let [store, a] = withChat(emptyStore(), 10, "a");
  let b; [store, b] = withChat(store, 11, "b");
  let c; [store, c] = withChat(store, 12, "c");
  store = markSynced(markSynced(store, a, 10), b, 11);
  store = setMessages(store, b, ask("b, edited offline"), 40);
  const merged = mergeServer(store, []);
  // a was saved and is gone from the account; b was changed here since; c was never uploaded.
  assert.deepEqual(merged.chats.map(x => x.id).sort(), [b, c].sort());
});

test("a chat deleted here is not brought back before the account confirms the deletion", () => {
  let [store, id] = withChat(emptyStore(), 10);
  store = markSynced(store, id, 10);
  store = deleteChat(store, id);
  assert.deepEqual(store.deleted, [id]);
  assert.deepEqual(mergeServer(store, [summary(id, 10)]).chats, []);
  store = confirmDeleted(store, [id]);
  assert.equal(store.deleted, undefined);
});

test("sync markers and pending deletions are kept in this browser", () => {
  const storage = memory();
  let [store, id] = withChat(emptyStore(), 10);
  store = mergeServer(markSynced(store, id, 10), [summary(id, 10), summary("cother", 5)]);
  store = deleteChat(store, "cgone");
  saveStore(storage, "u", store);
  const loaded = loadStore(storage, "u");
  assert.ok(isSynced(loaded.chats.find(c => c.id === id)!));
  assert.equal(loaded.chats.find(c => c.id === "cother")!.partial, true);
  assert.deepEqual(loaded.deleted, ["cgone"]);
});

test("when the browser store is full, copies the account already holds are forgotten before any chat", () => {
  let store = emptyStore(); const ids: string[] = [];
  for (let i = 0; i < 3; i++) { let id; [store, id] = withChat(store, 100 + i, `q${i}` + "x".repeat(400)); ids.push(id); }
  store = markSynced(store, ids[0], 100);
  const full = JSON.stringify(store).length;
  const storage = memory({}, full - 200);
  assert.ok(saveStore(storage, "u", store));
  const loaded = loadStore(storage, "u");
  assert.equal(loaded.chats.length, 3);
  assert.equal(loaded.chats.find(c => c.id === ids[0])!.partial, true);
  assert.ok(loaded.chats.find(c => c.id === ids[1])!.messages.length);
});

test("a chat changed here and later elsewhere keeps both copies when the list arrives", () => {
  let [store, id] = withChat(emptyStore(), 10, "first");
  store = markSynced(store, id, 10, "aaaaaaaaaaaaaaaa");
  store = setMessages(store, id, ask("added here"), 15);
  store = { ...store, activeId: id };
  const merged = mergeServer(store, [{ ...summary(id, 20, "Changed elsewhere"), version: "bbbbbbbbbbbbbbbb" }], "this device", 40);
  const account = merged.chats.find(c => c.id === id)!, copy = merged.chats.find(c => c.id !== id)!;
  assert.equal(account.partial, true); assert.equal(account.version, "bbbbbbbbbbbbbbbb"); assert.equal(account.title, "Changed elsewhere");
  assert.equal(copy.messages[0].text, "added here"); assert.match(copy.title, / \(this device\)$/);
  assert.equal(copy.version, undefined); assert.equal(copy.synced, undefined);
  assert.deepEqual(pendingUploads(merged).map(c => c.id), [copy.id]);
});

test("a refused save keeps this browser's copy as a new chat and takes the account's copy", () => {
  let [store, id] = withChat(emptyStore(), 10, "mine");
  store = { ...markSynced(store, id, 10, "aaaaaaaaaaaaaaaa"), activeId: id };
  store = setMessages(store, id, ask("mine, later"), 30);
  const after = keepBoth(store, id, { ...summary(id, 20, "Theirs"), version: "cccccccccccccccc" }, "this device", 50);
  assert.equal(after.chats.length, 2);
  const copy = after.chats.find(c => c.id !== id)!, theirs = after.chats.find(c => c.id === id)!;
  assert.equal(after.activeId, copy.id);
  assert.equal(copy.messages[0].text, "mine, later"); assert.ok(copy.title.length <= 80 && copy.title.endsWith("(this device)"));
  assert.equal(theirs.partial, true); assert.equal(theirs.version, "cccccccccccccccc"); assert.deepEqual(theirs.messages, []);
  assert.deepEqual(pendingUploads(after).map(c => c.id), [copy.id]);
  assert.equal(keepBoth(store, "cmissing", summary("cmissing", 1), "x"), store);
});

test("the account's version is remembered with the chat and survives a reload", () => {
  let [store, id] = withChat(emptyStore(), 10);
  store = markSynced(store, id, 10, "0123456789abcdef");
  const storage = memory();
  saveStore(storage, "user-1", store);
  assert.equal(loadStore(storage, "user-1").chats[0].version, "0123456789abcdef");
  const bad = { ...store, chats: [{ ...store.chats[0], version: "not-a-version" }] };
  saveStore(storage, "user-1", bad);
  assert.equal(loadStore(storage, "user-1").chats[0].version, undefined);
});
