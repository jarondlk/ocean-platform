"use client";
import { useEffect, useState } from "react";
import type { Locale } from "../../src/model";
import { PRESENTATION_STORAGE_KEY, restorePresentation } from "../../src/presentation";
import "./problem.css";

const COPY = {
  en: { missing: ["Page not found", "This address doesn't lead to a page in OCEAN."], failed: ["Something went wrong", "This page couldn't be shown."], home: "Go to OCEAN", again: "Try again" },
  ja: { missing: ["ページが見つかりません", "このアドレスのページはOCEANにありません。"], failed: ["問題が発生しました", "このページを表示できませんでした。"], home: "OCEANへ移動", again: "再試行" },
} as const;

/** A missing page, or a page that failed (with `retry`). Uses the language and theme chosen in OCEAN, else the browser's language. */
export function Problem({ kind, retry }: { kind: "missing" | "failed"; retry?: () => void }) {
  const [locale, setLocale] = useState<Locale>("en");
  useEffect(() => {
    let saved: string | null = null;
    try { saved = localStorage.getItem(PRESENTATION_STORAGE_KEY); } catch { /* storage is optional */ }
    const choice = restorePresentation(saved), chosen = saved === null && /^ja\b/i.test(navigator.language) ? "ja" : choice.locale;
    setLocale(chosen);
    document.documentElement.lang = chosen; document.documentElement.dataset.theme = choice.theme;
    document.title = `OCEAN · ${COPY[chosen][kind][0]}`;
  }, [kind]);
  const t = COPY[locale];
  return <main className="problem"><h1>{t[kind][0]}</h1><p>{t[kind][1]}</p>
    <div>{retry && <button className="button secondary" onClick={retry}>{t.again}</button>}<a className="button primary" href="/">{t.home}</a></div>
  </main>;
}
