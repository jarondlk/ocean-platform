"use client";
import { ArrowRight, Database, MessageSquare } from "lucide-react";
import { EXAMPLES } from "./assistant-chat";
import type { Locale } from "./model";
import "./home-view.css";

const say = (locale: Locale, en: string, ja: string) => locale === "en" ? en : ja;

/** Figures from the data currently loaded by the assistant (data/assistant/summary.json, built 2026-12-02). */
const FIGURES: readonly { value: string; en: string; ja: string }[] = [
  { value: "3,155", en: "eDNA samples (ANEMONE); 177 count twice", ja: "環境DNAの試料（ANEMONE）。177試料は2件と計上" },
  { value: "216", en: "different sampling positions; 316 named sites", ja: "異なる採水位置（地点名は316）" },
  { value: "2017–2023", en: "eDNA sampling years", ja: "環境DNAの採水年" },
  { value: "534", en: "CTD casts, 2024–2026", ja: "CTD観測（2024〜2026年）" },
];

export function HomeView({ locale, onAsk, onBrowse, canAsk, canBrowse }: {
  locale: Locale; onAsk: (question?: string) => void; onBrowse: () => void; canAsk: boolean; canBrowse: boolean;
}) {
  return <section className="home" aria-labelledby="home-title">
    <header className="home-intro">
      <h1 id="home-title">{say(locale, "Explore Japan's coastal ocean data", "日本沿岸の海洋データを探る")}</h1>
      <p>{say(locale, "Fish detected by environmental DNA, sea-surface temperature and CTD profiles.", "環境DNAで検出された魚、海面水温、CTD観測。")}</p>
    </header>
    <div className="home-actions">
      <button type="button" className="home-card" onClick={() => onAsk()} disabled={!canAsk}>
        <MessageSquare size={20} aria-hidden="true" />
        <span><strong>{say(locale, "Ask a question", "質問する")}</strong></span>
        <ArrowRight size={16} aria-hidden="true" />
      </button>
      <button type="button" className="home-card" onClick={onBrowse} disabled={!canBrowse}>
        <Database size={20} aria-hidden="true" />
        <span><strong>{say(locale, "Browse the data", "データを見る")}</strong></span>
        <ArrowRight size={16} aria-hidden="true" />
      </button>
    </div>
    <section className="home-section" aria-labelledby="home-try">
      <h2 id="home-try">{say(locale, "Try a question", "質問の例")}</h2>
      <ul className="home-examples">{EXAMPLES.map(example => <li key={example[0]}>
        <button type="button" disabled={!canAsk} onClick={() => onAsk(example[locale === "en" ? 0 : 1])}>{example[locale === "en" ? 0 : 1]}<ArrowRight size={14} aria-hidden="true" /></button>
      </li>)}</ul>
    </section>
    <section className="home-section" aria-labelledby="home-data">
      <h2 id="home-data">{say(locale, "What's in OCEAN", "OCEANのデータ")}</h2>
      <dl className="home-figures">{FIGURES.map(item => <div key={item.en}><dt>{say(locale, item.en, item.ja)}</dt><dd>{item.value}</dd></div>)}</dl>
    </section>
  </section>;
}
