/** Opens a page of `src` in a test, without a browser: hooks and effects run, replies are awaited, and controls can be used.
 *
 * React's server renderer draws a page only as it is before anything has loaded. This runs the page's own components with a small
 * stand-in for React's hooks until nothing changes any more, and lets React turn the result into HTML. No layout, focus or styles.
 */
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";

type Slot = { value?: any; set?: (next: any) => void; deps?: unknown[]; cleanup?: unknown };
type Instance = { slots: Slot[]; next: number; again: boolean; alive: boolean };
type Element = { type: any; key: string | null; props: any };
type Session = { dirty: boolean; effects: { instance: Instance; slot: Slot; run: () => unknown }[] };

let current: { instance: Instance; session: Session } | null = null;
const same = (a?: unknown[], b?: unknown[]) => !!a && !!b && a.length === b.length && a.every((v, i) => Object.is(v, b[i]));
function slot(): { slot: Slot; instance: Instance; session: Session; first: boolean } {
  assert.ok(current, "a hook was called outside a component");
  const { instance, session } = current, first = instance.next === instance.slots.length;
  if (first) instance.slots.push({});
  return { slot: instance.slots[instance.next++], instance, session, first };
}
function useState(initial: any) {
  const { slot: s, instance, session, first } = slot();
  if (first) {
    s.value = typeof initial === "function" ? initial() : initial;
    s.set = (next) => {
      const value = typeof next === "function" ? next(s.value) : next;
      if (Object.is(value, s.value) || !instance.alive) return;
      s.value = value;
      if (current?.instance === instance) instance.again = true; else session.dirty = true;
    };
  }
  return [s.value, s.set];
}
function useMemo(make: () => unknown, deps?: unknown[]) {
  const { slot: s, first } = slot();
  if (first || !same(s.deps, deps)) { s.value = make(); s.deps = deps; }
  return s.value;
}
function useEffect(run: () => unknown, deps?: unknown[]) {
  const { slot: s, instance, session, first } = slot();
  if (first || !same(s.deps, deps)) session.effects.push({ instance, slot: s, run });
  s.deps = deps;
}
let ids = 0;
const hooks = { ...React, useState, useMemo, useEffect, useLayoutEffect: useEffect, useCallback: (f: unknown, deps?: unknown[]) => useMemo(() => f, deps),
  useRef: (value: unknown) => useMemo(() => ({ current: value }), []), useId: () => useMemo(() => `id${ids++}`, []), memo: (component: unknown) => component };

const nodeRequire = createRequire(import.meta.url), src = new URL("../src/", import.meta.url), loaded = new Map<string, any>();
/** The maps drawn so far; the real one needs a browser. */
export const maps: any[] = [];
/** One file of `src` with everything it uses. */
export function load(name: string): any {
  const file = [name, `${name}.ts`, `${name}.tsx`].find((f) => /\.tsx?$/.test(f) && existsSync(new URL(f, src)))!;
  if (loaded.has(file)) return loaded.get(file);
  const module = { exports: {} as Record<string, any> };
  loaded.set(file, module.exports);
  const code = ts.transpileModule(readFileSync(new URL(file, src), "utf8"), { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX } }).outputText;
  new Function("require", "module", "exports", code)((id: string) => id === "react" ? hooks : id.endsWith(".css") ? {}
    : id.endsWith(".json") ? { __esModule: true, default: JSON.parse(readFileSync(new URL(id, src), "utf8")) } : id.startsWith("./") ? load(id.slice(2)) : nodeRequire(id), module, module.exports);
  if (name === "catalogue-map") module.exports.CatalogueMap = (props: any) => { maps.push(props); return React.createElement("div", { "data-map": props.label }); };
  return module.exports;
}

const isElement = (node: any): node is Element => React.isValidElement(node);
const children = (node: any): any[] => Array.isArray(node) ? node.flatMap(children) : isElement(node) ? [node, ...children(node.props.children)] : [];
const text = (node: any): string => Array.isArray(node) ? node.map(text).join("") : isElement(node) ? text(node.props.children) : typeof node === "string" || typeof node === "number" ? String(node) : "";
const pause = () => new Promise((done) => setImmediate(done));

export type Page = {
  html: () => string;
  /** The text of the first element of this type (and class) in the page. */
  text: (type?: string, className?: string) => string;
  /** Each row of a table's body, as the texts of its cells. */
  rows: (index?: number) => string[][];
  /** Links as [text, address]. */
  links: () => [string, string][];
  /** Uses the button, link or tab with exactly this text. */
  click: (name: string) => Promise<void>;
  /** Gives the form control with this label, or this attribute value, a new value. */
  change: (name: string, value: string | boolean) => Promise<void>;
  submit: () => Promise<void>;
  /** Shows the same page with other props. */
  update: (props: object) => Promise<void>;
};

/** Opens a component and waits until everything it asked for has arrived. */
export async function open(component: any, props: object): Promise<Page> {
  const session: Session = { dirty: true, effects: [] }, instances = new Map<string, Instance>();
  let tree: any = null, shown = props;
  const draw = () => {
    session.dirty = false; session.effects = [];
    const seen = new Set<string>();
    const expand = (node: any, path: string): any => {
      if (Array.isArray(node)) return node.map((child, i) => expand(child, `${path}/${isElement(child) && child.key != null ? `$${child.key}` : i}`));
      if (!isElement(node)) return node;
      if (typeof node.type !== "function") {
        if (typeof node.type === "object" || node.props.children === undefined) return node;
        const { children: inner, ...rest } = node.props, drawn = expand(inner, `${path}/${String(node.type)}`);
        return React.createElement(node.type, { ...rest, key: node.key }, ...(Array.isArray(drawn) ? [drawn.map((child, i) => isElement(child) && child.key == null ? React.cloneElement(child as any, { key: `#${i}` }) : child)] : [drawn]));
      }
      const id = `${path}/${node.type.name}`;
      seen.add(id);
      const instance = instances.get(id) ?? { slots: [], next: 0, again: false, alive: true };
      instances.set(id, instance);
      let result: any, tries = 0, effects = session.effects.length;
      do {
        assert.ok(++tries < 25, `${node.type.name} keeps changing itself while it is drawn`);
        instance.next = 0; instance.again = false; session.effects.length = effects;
        const outer = current; current = { instance, session };
        try { result = node.type(node.props); } finally { current = outer; }
      } while (instance.again);
      const drawn = expand(result, id);
      return node.key == null ? drawn : React.createElement(React.Fragment, { key: node.key }, drawn);
    };
    tree = expand(React.createElement(component, shown as any), "");
    for (const [id, instance] of instances) if (!seen.has(id)) {
      instance.alive = false; instances.delete(id);
      for (const s of instance.slots) if (typeof s.cleanup === "function") s.cleanup();
    }
    for (const { slot: s, run } of session.effects) { if (typeof s.cleanup === "function") s.cleanup(); s.cleanup = run(); }
  };
  const settle = async () => {
    for (let round = 0, idle = 0; idle < 20; round++) {
      assert.ok(round < 2000, "the page never settles");
      if (session.dirty) { draw(); idle = 0; } else { await pause(); idle++; }
    }
  };
  const event = (more: object = {}) => ({ button: 0, preventDefault() {}, stopPropagation() {}, nativeEvent: {}, ...more });
  const all = () => children(tree), host = (type: string) => all().filter((e) => e.type === type);
  const control = (name: string) => {
    const kinds = ["input", "select", "textarea"], label = all().find((e) => e.type === "label" && text(e).startsWith(name));
    const found = label && (children(label.props.children).find((e) => kinds.includes(e.type)) ?? all().find((e) => e.props.id && e.props.id === label.props.htmlFor))
      || all().find((e) => kinds.includes(e.type) && [e.props["aria-label"], e.props.placeholder].includes(name));
    assert.ok(found, `no control is named “${name}”`); return found as Element;
  };
  await settle();
  const page: Page = {
    html: () => renderToStaticMarkup(React.createElement(React.Fragment, null, tree)).replaceAll("&quot;", '"').replaceAll("&#x27;", "'"),
    text: (type, className) => { if (!type) return text(tree); const found = host(type).find((e) => !className || String(e.props.className ?? "").split(" ").includes(className)); assert.ok(found, `the page has no ${type}${className ? `.${className}` : ""}`); return text(found); },
    rows: (index = 0) => { const body = host("tbody")[index]; assert.ok(body, `the page has no table ${index + 1}`); return children(body.props.children).filter((e) => e.type === "tr").map((row) => children(row.props.children).filter((e) => e.type === "td" || e.type === "th").map(text)); },
    links: () => host("a").map((e) => [text(e), e.props.href]),
    click: async (name) => {
      const found = all().find((e) => ["a", "button"].includes(e.type) && text(e).trim() === name);
      assert.ok(found, `nothing to click is named “${name}”`); assert.ok(!found.props.disabled, `“${name}” is off`);
      found.props.onClick(event()); await settle();
    },
    change: async (name, value) => { control(name).props.onChange(event({ target: typeof value === "boolean" ? { checked: value } : { value } })); await settle(); },
    submit: async () => { const form = host("form")[0]; assert.ok(form, "the page has no form"); await form.props.onSubmit(event()); await settle(); },
    update: async (next) => { shown = next; session.dirty = true; await settle(); },
  };
  return page;
}

/** What pages ask of a browser, with nothing behind it. Returns the addresses the page has moved to. */
export function browser(search = ""): { search: string; went: string[] } {
  const stored = new Map<string, string>(), listeners = new Map<string, Set<() => void>>();
  const location = { search, href: `https://ocean.test/${search}`, origin: "https://ocean.test", pathname: "/", hash: "" }, went: string[] = [];
  const move = (_: unknown, __: string, url: string) => { const to = new URL(url, location.href); Object.assign(location, { search: to.search, href: to.href, hash: to.hash }); went.push(url); };
  const window = { location, history: { state: null, pushState: move, replaceState: move }, scrollTo() {}, dispatchEvent: (e: { type: string }) => { for (const f of listeners.get(e.type) ?? []) f(); return true; },
    addEventListener: (type: string, f: () => void) => { listeners.set(type, (listeners.get(type) ?? new Set()).add(f)); }, removeEventListener: (type: string, f: () => void) => { listeners.get(type)?.delete(f); } };
  const document = { getElementById: () => null, activeElement: null, body: null, title: "" };
  const localStorage = { getItem: (key: string) => stored.get(key) ?? null, setItem: (key: string, value: string) => { stored.set(key, value); }, removeItem: (key: string) => { stored.delete(key); } };
  for (const [name, value] of Object.entries({ window, document, localStorage, requestAnimationFrame: () => 0, PopStateEvent: class { type: string; constructor(type: string) { this.type = type; } } })) Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
  return { get search() { return location.search; }, went };
}

/** An API that knows only these replies: by path, or by path and the request. A number is an error status. */
export function api(replies: Record<string, unknown>) {
  const asked: [string, any][] = [];
  const fetcher = async (path: string, init?: RequestInit) => {
    const body = JSON.parse(String(init?.body ?? "{}")), known = replies[path], reply = typeof known === "function" ? known(body) : known;
    asked.push([path, body]);
    return typeof reply === "number" || reply === undefined ? new Response(JSON.stringify({ error: { code: "test", message: "Test" } }), { status: (reply as number) ?? 404 }) : new Response(JSON.stringify(reply));
  };
  return { fetcher, asked };
}
