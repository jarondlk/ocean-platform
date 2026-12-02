"use client";
/** Local layout check for the signed-in home page. */
import { useState } from "react";
import { HomeView } from "../../../../src/home-view";
import type { Locale } from "../../../../src/model";

export default function HomeDevelopmentPage() {
  const [locale, setLocale] = useState<Locale>("en"), [last, setLast] = useState("");
  return <div style={{ minHeight: "100vh", background: "var(--canvas)" }}>
    <aside style={{ padding: 8, fontSize: 12, borderBottom: "1px solid var(--line)" }}>Local home check · <button onClick={() => setLocale(locale === "en" ? "ja" : "en")}>{locale === "en" ? "日本語" : "English"}</button> {last}</aside>
    <HomeView locale={locale} canAsk canBrowse onAsk={q => setLast(`ask: ${q ?? "(open chat)"}`)} onBrowse={() => setLast("browse")} />
  </div>;
}
