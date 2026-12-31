import assert from "node:assert/strict";
import test from "node:test";
import React from "react";
import * as runtime from "../src/runtime.ts";
import { browser, load, open } from "./draw.ts";

const bootstrap = { version: runtime.RUNTIME_VERSION, deployment: "v1", permission_revision: "r1",
  identity: { id: "11111111-1111-4111-8111-111111111111", display_name: "Fixture", role: "researcher", account_type: "research", status: "active", permissions: ["chat:use", "data:read", "data:upload", "profile:read"] },
  capabilities: Object.fromEntries(runtime.RUNTIME_DESTINATIONS.map((key) => { const ready = ["research", "settings", "about"].includes(key);
    return [key, { status: ready ? "ready" : "disabled", reason: ready ? null : "Off", required_permissions: [...runtime.REQUIRED_PERMISSIONS[key]] }]; })) };

/** The application on its chat page, with an answer that arrives when the test says so. */
async function chatting() {
  browser();
  const quiet = { addEventListener() {}, removeEventListener() {} };
  Object.assign(globalThis.window, quiet, { localStorage, matchMedia: () => ({ matches: true, ...quiet }), setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {} });
  Object.assign(globalThis.document, quiet, { documentElement: { dataset: {} }, visibilityState: "visible" });
  const asked: string[] = []; let send!: (event: object) => void, stopped = false;
  const fetcher = async (path: string, init?: RequestInit) => {
    if (path === "/v1/runtime") return Response.json(bootstrap);
    if (path.endsWith("/chats/list")) return Response.json({ chats: [] });
    if (path !== "/research/assistant/chat") return new Response("{}", { status: 503 });
    asked.push(JSON.parse(String(init!.body)).messages.at(-1).text);
    return new Response(new ReadableStream<Uint8Array>({ start(out) {
      init!.signal!.addEventListener("abort", () => { stopped = true; out.error(new DOMException("Stopped", "AbortError")); });
      send = (event) => { out.enqueue(new TextEncoder().encode(`${JSON.stringify(event)}\n`)); if ((event as { type: string }).type === "done") out.close(); };
    } }));
  };
  const props = { initialDestination: "research", fetcher }, page = await open(load("runtime-app").RuntimeApp, props);
  return { page, asked, send: async (event: object) => { send(event); await page.update(props); }, stopped: () => stopped };
}
const chatPart = (html: string) => /<section class="runtime-destination assistant-page"[^>]*>/.exec(html)![0];

test("an answer goes on while another section is open, and a question being written stays", async () => {
  const { page, asked, send, stopped } = await chatting();
  await page.change("Your question", "Which fish?"); await page.submit();
  await send({ type: "text", delta: "Mullet" }); await page.change("Your question", "And where");
  await page.click("Home");
  assert.match(chatPart(page.html()), /hidden/); assert.equal(stopped(), false);
  // One chosen on Home meanwhile waits behind it.
  await page.click(load("assistant-chat").EXAMPLES[0][0]);
  assert.doesNotMatch(chatPart(page.html()), /hidden/);
  await send({ type: "done", answer: "Mullet, in 5 samples.", sources: [], incomplete: true });
  assert.match(page.html(), /Mullet, in 5 samples\..*This answer was cut off before its end/s);
  assert.ok(page.html().includes(`And where\n${load("assistant-chat").EXAMPLES[0][0]}</textarea>`)); assert.deepEqual(asked, ["Which fish?"]);
});

test("a growing answer is followed until the reader scrolls up, and again at its end or in another chat", async () => {
  let scrolled = 0, bottom = 100, onScroll: (event: object) => void;
  const box = { scrollTop: 0, getBoundingClientRect: () => ({ bottom: 100 }) };
  const end = { current: { scrollIntoView: () => { scrolled++; }, getBoundingClientRect: () => ({ bottom }) } };
  const { useFollow } = load("page-hooks");
  const Probe = ({ place, text }: { place: string; text: string }) => { onScroll = useFollow(end, place, text); return React.createElement("p", null, text); };
  const page = await open(Probe, { place: "a", text: "1" });
  const scroll = (scrollTop: number, below: number, reported = true) => { box.scrollTop = scrollTop; bottom = 100 + below; if (reported) onScroll({ currentTarget: box }); };
  const grows = async (text: string, place = "a") => { const before = scrolled; await page.update({ place, text }); return scrolled > before; };
  assert.equal(await grows("2"), true); scroll(300, 0);
  scroll(200, 100); assert.equal(await grows("3"), false);
  scroll(250, 90); assert.equal(await grows("4"), false);
  scroll(330, 10); assert.equal(await grows("5"), true);
  scroll(100, 300); assert.equal(await grows("6"), false); assert.equal(await grows("7", "b"), true);
  scroll(0, 200, false); assert.equal(await grows("8", "b"), false); // the text came before the browser reported the scroll
});
