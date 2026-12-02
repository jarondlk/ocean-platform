"use client";
/** Local chat UI against assistant/dev_server.py (real model and data, fixed test user). */
import { useState } from "react";
import { AssistantChat } from "../../../src/assistant-chat";
import type { Locale } from "../../../src/model";

export default function AssistantDevelopmentPage() {
  const [locale, setLocale] = useState<Locale>("en");
  return <div style={{ height: "100vh", display: "flex", flexDirection: "column", background: "var(--canvas)" }}>
    <aside style={{ padding: 8, fontSize: 12, borderBottom: "1px solid var(--line)" }}>Local assistant check · test user ·{" "}
      <button onClick={() => setLocale(locale === "en" ? "ja" : "en")}>{locale === "en" ? "日本語" : "English"}</button></aside>
    <AssistantChat locale={locale} accessKey="local" fetcher={(path, init) => fetch(path, init)} />
  </div>;
}
