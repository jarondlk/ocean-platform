"use client";
/** Local Context Catalog check: the real page code over a summary captured from the beta catalogue (public/, not committed). */
import { useMemo, useState } from "react";
import { ContextCatalog } from "../../../src/context-catalog";
import { createCatalogueClient } from "../../../src/catalogue-service";
import { parseSummary } from "../../../src/catalogue-summary";
import type { Locale } from "../../../src/model";
import "../../../src/catalogue-browser.css";

export function CatalogueDevelopment() {
  const [locale, setLocale] = useState<Locale>("en");
  const [slow, setSlow] = useState(false);
  const client = useMemo(() => {
    const base = createCatalogueClient();
    let asked = 0;
    return { ...base, summary: async (signal?: AbortSignal) => {
      if (slow && asked++ < 1) return { status: "building" as const, retryAfter: 3 };
      // A summary captured from the beta catalogue arrives once via window.name and is kept in this origin's storage.
      if (window.name.startsWith("ocean-fixture:")) { localStorage.setItem("ocean-catalogue-fixture", window.name.slice(14)); window.name = ""; }
      const stored = localStorage.getItem("ocean-catalogue-fixture");
      const value = parseSummary(stored ? JSON.parse(stored) : await (await fetch("/catalogue-summary.json", { signal })).json());
      if (!value) throw Object.assign(new Error("bad fixture"), { code: "invalid_response" });
      return value;
    } };
  }, [slow]);
  return <div style={{ height: "100vh", overflowY: "auto", background: "var(--canvas)" }} className="dev-scroll">
    <aside style={{ padding: 8, fontSize: 12, borderBottom: "1px solid var(--line)", display: "flex", gap: 8 }}>Local catalogue check ·
      <button onClick={() => setLocale(locale === "en" ? "ja" : "en")}>{locale === "en" ? "日本語" : "English"}</button>
      <button onClick={() => document.documentElement.dataset.theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark"}>theme</button>
      <button aria-pressed={slow} onClick={() => setSlow(!slow)}>building first</button></aside>
    <ContextCatalog key={String(slow)} locale={locale} accessKey="local" client={client} />
  </div>;
}
