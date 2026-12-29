/** Focus, title and size: what the browser does by itself when a new page loads, but not when only part of one changes. */
import { useCallback, useEffect, useRef, useState, type RefObject } from "react";
import { jump } from "./my-data";

export const focusMain = () => document.getElementById("main-content")?.focus({ preventScroll: true });
/** Open an address in another section, and start reading it at its top. */
export const openElsewhere = (url: string) => { jump(url); requestAnimationFrame(() => { document.getElementById("main-content")?.scrollTo({ top: 0 }); focusMain(); }); };

/** Moves focus to the main area when another page of the section opens, however it was opened. Not for the first one. */
export function usePageFocus(page: string | null) {
  const last = useRef<string | null>(null);
  useEffect(() => { if (page !== null && last.current !== null && last.current !== page) focusMain(); last.current = page; }, [page]);
}

/** Keeps the page's heading in the tab's title, also after the application has set its own. */
export function usePageTitle(content: RefObject<HTMLElement | null>, section: string, ready = true) {
  useEffect(() => {
    if (!ready || !content.current) return;
    const set = () => { const title = `OCEAN · ${content.current?.querySelector("h1")?.textContent || section}`; if (document.title !== title) document.title = title; };
    const watch = new MutationObserver(set), changes = { childList: true, characterData: true, subtree: true };
    set(); watch.observe(content.current, changes); watch.observe(document.head, changes);
    return () => watch.disconnect();
  }, [content, section, ready]);
}

/** Call with an element's id just before the change that removes the control in use: focus then goes to that element. */
export function useRefocus(): (id: string) => void {
  const next = useRef<string | null>(null);
  useEffect(() => {
    const id = next.current; next.current = null;
    if (id && (!document.activeElement || document.activeElement === document.body)) document.getElementById(id)?.focus();
  });
  return useCallback((id: string) => { next.current = id; }, []);
}

/** The width an element has on the page, so that a drawing's text keeps its size. */
export function useWidth(least: number, most: number, first: number): [number, (element: HTMLElement | null) => (() => void) | undefined] {
  const [width, setWidth] = useState(first);
  const ref = useCallback((element: HTMLElement | null) => {
    if (!element) return;
    const watch = new ResizeObserver(() => { if (element.clientWidth) setWidth(Math.min(most, Math.max(least, element.clientWidth))); });
    watch.observe(element); return () => watch.disconnect();
  }, [least, most]);
  return [width, ref];
}
/** For a control that must keep focus while it can't be used: its handler has to ignore it. */
export const off = (is: boolean) => ({ "aria-disabled": is || undefined });
