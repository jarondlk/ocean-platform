import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";
import * as chatStore from "../src/chat-store.ts";
import type { Chat, KeyValueStorage, StoredMessage } from "../src/chat-store.ts";
import * as presentation from "../src/presentation.ts";
import * as runtime from "../src/runtime.ts";

const nodeRequire = createRequire(import.meta.url), none = () => null, USER = "11111111-1111-4111-8111-111111111111";
const bootstrap = runtime.parseRuntimeBootstrap({ version: runtime.RUNTIME_VERSION, deployment: "v1", permission_revision: "r1",
  identity: { id: USER, display_name: "Fixture", role: "researcher", account_type: "research", status: "active", permissions: ["chat:use", "data:read", "data:upload", "profile:read"] },
  capabilities: Object.fromEntries(runtime.RUNTIME_DESTINATIONS.map(key => { const ready = ["research", "catalogue", "data", "settings", "about"].includes(key);
    return [key, { status: ready ? "ready" : "disabled", reason: ready ? null : "Off", required_permissions: [...runtime.REQUIRED_PERMISSIONS[key]] }]; })) });

let state: runtime.RuntimeState = { status: "loading" }, preferences = presentation.defaultPresentation();
/** The component's real code, with the pages around it left out and its first two kinds of state chosen by the test. */
const app = (() => {
  const isolated: Record<string, unknown> = {
    react: { ...React, useCallback: (f: unknown) => f, useMemo: (f: () => unknown) => f(), useEffect() {}, useRef: (current: unknown) => ({ current }),
      useState: (initial: unknown) => [(initial as { status?: string })?.status === "loading" ? state : initial === presentation.defaultPresentation ? preferences : typeof initial === "function" ? initial() : initial, () => undefined] },
    "./application-shell": { ApplicationShell: none, ShellDialog: none }, "./shell-panels": { ShellSplitPanels: none }, "./edna-pages": { ReleaseNotes: none },
    "./context-catalog": { ContextCatalog: none }, "./assistant-chat": { AssistantChat: none }, "./home-view": { HomeView: none }, "./system-evaluation": { AdminArea: none },
    "./my-data-page": { MyData: none }, "./catalogue-service": { createCatalogueClient: () => ({}) }, "./my-data": { createMyDataClient: () => ({}) },
    "./runtime": runtime, "./presentation": presentation, "./chat-store": chatStore,
  };
  const code = ts.transpileModule(readFileSync(new URL("../src/runtime-app.tsx", import.meta.url), "utf8"),
    { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX } }).outputText;
  const module = { exports: {} as Record<string, any> };
  new Function("require", "module", "exports", code)((name: string) => isolated[name] ?? nodeRequire(name), module, module.exports);
  return module.exports;
})();
const shell = (destination: string, extra: object = {}) => app.RuntimeApp({ initialDestination: destination, fetcher: async () => new Response(), ...extra }).props.children[0].props;

test("the menu link of the open section leads back to its first page", () => {
  state = { status: "ready", bootstrap };
  const pushed: string[] = [], events: string[] = [], location = { pathname: "/", search: "" };
  Object.assign(globalThis, { requestAnimationFrame: none, PopStateEvent: class { type: string; constructor(type: string) { this.type = type; } },
    window: { location, history: { pushState: (_: unknown, __: string, url: string) => pushed.push(url) }, dispatchEvent: (event: { type: string }) => events.push(event.type) } });
  const follow = (destination: string, search: string, to: string) => { location.search = search; pushed.length = events.length = 0; shell(destination).onNavigate({ id: to }); return [[...pushed], [...events]]; };
  assert.deepEqual(follow("catalogue", "?view=catalogue&site=1", "catalogue"), [["/?view=catalogue"], ["popstate"]]);
  assert.deepEqual(follow("data", "?view=data&dataset=1", "data"), [["/?view=data"], ["popstate"]]);
  assert.deepEqual(follow("data", "?view=data", "data"), [[], []]);
  assert.deepEqual(follow("data", "?view=data&dataset=1", "catalogue"), [["/?view=catalogue"], []]);
});

test("the language button's name includes the letters it shows", () => {
  for (const [locale, name] of [["en", "Switch language: EN"], ["ja", "言語を切り替え: JA"]] as const) {
    preferences = { ...presentation.defaultPresentation(), locale };
    assert.match(renderToStaticMarkup(shell("home").actions), new RegExp(`aria-label="${name}"`));
  }
  preferences = presentation.defaultPresentation();
});

test("a page that only reports a state has a main heading, and no service code is shown", () => {
  for (const status of ["loading", "unauthorized", "forbidden", "unavailable", "error"] as const) {
    state = status === "loading" ? { status } : { status, message: "", retryable: true };
    const page = renderToStaticMarkup(shell("home").children);
    assert.equal(page.match(/<h2 aria-level="1">/g)?.length, 1, status);
  }
  state = { status: "unavailable", message: "", retryable: true };
  assert.match(renderToStaticMarkup(shell("home").children), /OCEAN is temporarily unavailable/);
  state = { status: "ready", bootstrap };
  const tools = renderToStaticMarkup(shell("tools").children);
  assert.match(tools, /<h1>Tools<\/h1>.*<h2 aria-level="2">Tools unavailable<\/h2>/); assert.doesNotMatch(tools, /disabled/);
});

function memory(): KeyValueStorage & { data: Map<string, string> } {
  const data = new Map<string, string>();
  return { data, getItem: key => data.get(key) ?? null, setItem: (key, value) => { data.set(key, value); }, removeItem: key => { data.delete(key); }, get length() { return data.size; }, key: index => [...data.keys()][index] ?? null };
}
const messages: StoredMessage[] = [{ role: "user", text: "Which fish?" }, { role: "assistant", text: "Mullet.", status: "done" }];
const chat = (id: string, extra: Partial<Chat> = {}): Chat => ({ id, title: id, created: 1, updated: 100, archived: false, messages, ...extra });

test("signing out forgets chats the account holds and keeps every change it doesn't", () => {
  const storage = memory(), other = chatStore.storeKey("22222222-2222-4222-8222-222222222222");
  storage.setItem(other, "{}");
  chatStore.saveStore(storage, USER, { version: 2, activeId: "held", deleted: ["gone"], chats: [
    chat("held", { synced: 100 }), chat("listed", { synced: 100, messages: [], partial: true }),
    chat("new"), chat("changed", { synced: 90 }),
    // Last saved from a device whose clock is ahead, then continued here.
    chat("behind", { synced: 500 }),
  ] });
  app.forgetSavedChats(storage, USER);
  const kept = chatStore.loadStore(storage, USER);
  assert.deepEqual(kept.chats.map(c => c.id).sort(), ["behind", "changed", "new"]);
  assert.deepEqual(kept.chats[0].messages.map(m => m.text), ["Which fish?", "Mullet."]); assert.equal(kept.activeId, null); assert.deepEqual(kept.deleted, ["gone"]);
  assert.equal(storage.getItem(other), "{}");
});

test("signing out leaves nothing when the account holds every chat, and leaves what it can't read", () => {
  const storage = memory();
  chatStore.saveStore(storage, USER, { version: 2, activeId: null, chats: [chat("held", { synced: 100 })] });
  app.forgetSavedChats(storage, USER);
  assert.equal(storage.data.size, 0);
  storage.setItem(chatStore.storeKey(USER), "not json");
  app.forgetSavedChats(storage, USER);
  assert.equal(storage.getItem(chatStore.storeKey(USER)), "not json");
});
