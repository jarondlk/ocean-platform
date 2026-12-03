"use client";
/** Local chat UI against assistant/dev_server.py (real model and data, fixed test user). */
import { useEffect, useState } from "react";
import { AssistantChat } from "../../../src/assistant-chat";
import type { Locale } from "../../../src/model";
import { CatalogueDevelopment } from "./catalogue-dev";
import { AdminDevelopment } from "./admin-dev";
import { ShellDevelopment } from "./shell-dev";

export default function AssistantDevelopmentPage() {
  const [locale, setLocale] = useState<Locale>("en");
  const [view, setView] = useState<string | null>(null);
  useEffect(() => {
    // ?shell=1 switches this tab to the whole signed-in app (kept for the tab); ?shell=0 returns to the single views.
    const query = new URLSearchParams(window.location.search), shell = query.get("shell");
    if (shell === "1") sessionStorage.setItem("ocean-dev-shell", "1");
    if (shell === "0") sessionStorage.removeItem("ocean-dev-shell");
    setView(sessionStorage.getItem("ocean-dev-shell") ? "shell" : query.get("view"));
  }, []);
  if (view === "shell") return <ShellDevelopment />;
  if (view === "catalogue") return <CatalogueDevelopment />;
  if (view === "admin") return <AdminDevelopment />;
  return <div style={{ height: "100vh", display: "flex", flexDirection: "column", background: "var(--canvas)" }}>
    <aside style={{ padding: 8, fontSize: 12, borderBottom: "1px solid var(--line)" }}>Local assistant check · test user ·{" "}
      <button onClick={() => setLocale(locale === "en" ? "ja" : "en")}>{locale === "en" ? "日本語" : "English"}</button></aside>
    <AssistantChat locale={locale} userId="local" fetcher={(path, init) => fetch(path, init)} />
  </div>;
}
