"use client";
/** Local chat UI against assistant/dev_server.py (real model and data, fixed test user). */
import { useEffect, useState } from "react";
import { AssistantChat } from "../../../src/assistant-chat";
import type { Locale } from "../../../src/model";
import { CatalogueDevelopment } from "./catalogue-dev";
import { AdminDevelopment } from "./admin-dev";

export default function AssistantDevelopmentPage() {
  const [locale, setLocale] = useState<Locale>("en");
  const [view, setView] = useState<string | null>(null);
  useEffect(() => setView(new URLSearchParams(window.location.search).get("view")), []);
  if (view === "catalogue") return <CatalogueDevelopment />;
  if (view === "admin") return <AdminDevelopment />;
  return <div style={{ height: "100vh", display: "flex", flexDirection: "column", background: "var(--canvas)" }}>
    <aside style={{ padding: 8, fontSize: 12, borderBottom: "1px solid var(--line)" }}>Local assistant check · test user ·{" "}
      <button onClick={() => setLocale(locale === "en" ? "ja" : "en")}>{locale === "en" ? "日本語" : "English"}</button></aside>
    <AssistantChat locale={locale} userId="local" fetcher={(path, init) => fetch(path, init)} />
  </div>;
}
