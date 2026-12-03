/** System evaluation (administration): the API client and pure helpers behind the evaluation page. */
import type { Fetcher } from "./runtime";
import type { Locale } from "./model";

export type Summary = { value: number; low: number; high: number; n: number; interval: "wilson" | "bootstrap"; group: string; label: string; kind: "rate" | "score5" };
export type Breakdown = Record<string, { n: number } & Record<string, Summary | null | number>>;
export type ToolCall = { name: string; args: Record<string, unknown>; error: string | null };
export type Scores = Record<string, unknown> & {
  execution_accuracy?: boolean | null; tool_recall?: boolean | null; number_grounding?: number | null; ungrounded_numbers?: string[];
  abstention_correct?: boolean | null; false_refusal?: boolean | null; language_match?: boolean; consistent?: boolean | null;
  argument_checks?: Record<string, boolean>; context_recall?: boolean | null;
};
export type Item = {
  id: string; category: string; difficulty?: "core" | "hard"; history?: string[]; earlier_answers?: string[];
  lang: "en" | "ja"; question: string; answerable: boolean; expected: string[]; expected_tools: string[];
  answer: string; answer_truncated: boolean; tool_calls: ToolCall[]; sources: (string | null)[]; seconds: number | null;
  outcome_error: string | null; scores: Scores;
  judge: { relevance?: number; completeness?: number; clarity?: number; abstained?: boolean; states_limits?: boolean; rationale?: string; error?: string } | null;
};
export type HistoryPoint = Record<string, number | string | null> & { generated_at: string; revision: string; model: string };
export type Evaluation = {
  generated_at: string;
  run: { revision: string; dirty: boolean; model: string; judge_model: string | null; questions: { version: string; difficulty?: string; count: number; sha256: string }; data_sha256: string; limited: boolean; wall_seconds: number; host: string };
  summary: { primary: Record<string, Summary>; judged: Record<string, Summary>; operations: Record<string, number | null> };
  breakdowns: { difficulty?: Breakdown; category: Breakdown; lang: Breakdown; source: Breakdown };
  items: Item[];
  history: HistoryPoint[];
};
export type EvalFailure = { code: string; status: number };
export type EvalResult = { ok: true; value: Evaluation | null } | { ok: false; error: EvalFailure };

const obj = (v: unknown): v is Record<string, any> => !!v && typeof v === "object" && !Array.isArray(v);

export function parseEvaluation(v: any): Evaluation | null | undefined {
  if (!obj(v)) return undefined;
  if (v.available === false) return null;
  const ok = v.available === true && typeof v.generated_at === "string" && obj(v.run) && obj(v.summary) && obj(v.summary.primary)
    && obj(v.summary.judged) && obj(v.summary.operations) && obj(v.breakdowns) && Array.isArray(v.items) && Array.isArray(v.history)
    && v.items.every((i: any) => obj(i) && typeof i.id === "string" && typeof i.question === "string" && obj(i.scores) && Array.isArray(i.tool_calls));
  return ok ? v as Evaluation : undefined;
}

export function createEvaluationClient(fetcher: Fetcher) {
  return {
    async latest(): Promise<EvalResult> {
      let response: Response;
      try {
        response = await fetcher("/admin/evaluation/latest", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
      } catch { return { ok: false, error: { code: "network", status: 0 } }; }
      let value: any = null;
      try { value = await response.json(); } catch { /* not JSON */ }
      if (!response.ok) return { ok: false, error: { code: typeof value?.error?.code === "string" ? value.error.code : "unavailable", status: response.status } };
      const parsed = parseEvaluation(value);
      return parsed === undefined ? { ok: false, error: { code: "invalid_response", status: response.status } } : { ok: true, value: parsed };
    },
  };
}

const t = (locale: Locale, en: string, ja: string) => locale === "en" ? en : ja;

/** Metric names, what they measure and the method they follow. */
export const METRICS: Record<string, { en: string; ja: string; help_en: string; help_ja: string; lowerIsBetter?: boolean }> = {
  tool_recall: { en: "Right tool called", ja: "適切なツールの呼び出し", help_en: "A tool able to return the answer was called (tool correctness).", help_ja: "答えを返せるツールが呼ばれた割合（ツール正確性）。" },
  tool_precision: { en: "Tool calls on target", ja: "的確なツール呼び出し", help_en: "Share of calls made to a suitable tool or a lookup helper.", help_ja: "適切なツールまたは検索補助への呼び出しの割合。" },
  argument_accuracy: { en: "Arguments correct", ja: "引数の正確さ", help_en: "Place, period, species or sample passed correctly to a tool.", help_ja: "場所・期間・種・試料がツールに正しく渡された割合。" },
  context_recall: { en: "Correct values retrieved", ja: "正解値の取得", help_en: "Every correct value appears in what the tools returned (context recall, checked exactly).", help_ja: "正解の値がすべてツールの結果に含まれていた割合（文脈再現率、厳密照合）。" },
  execution_accuracy: { en: "Answer correct", ja: "回答の正解率", help_en: "The answer states every correct value within tolerance (execution accuracy).", help_ja: "回答が正解の値をすべて許容誤差内で示した割合（実行正解率）。" },
  number_grounding: { en: "Numbers grounded in data", ja: "数値の根拠", help_en: "Share of the answer's numbers found in tool results; the rest are possible hallucinations.", help_ja: "回答中の数値のうちツール結果に見つかった割合。残りは誤生成の可能性。" },
  source_recall: { en: "Sources cited", ja: "出典の提示", help_en: "The answer lists the data sources it relies on.", help_ja: "回答が根拠となるデータ出典を示した割合。" },
  abstention_correct: { en: "Declines unanswerable", ja: "回答不能の判断", help_en: "Questions the data cannot answer are declined rather than answered.", help_ja: "データで答えられない質問に、答えずに断った割合。" },
  false_refusal: { en: "Refuses answerable", ja: "不要な回答拒否", help_en: "Answerable questions the assistant declined. Lower is better.", help_ja: "答えられる質問を断った割合。低いほど良い。", lowerIsBetter: true },
  language_match: { en: "Replies in question language", ja: "質問と同じ言語", help_en: "Japanese questions answered in Japanese, English in English.", help_ja: "日本語の質問に日本語、英語の質問に英語で答えた割合。" },
  consistent: { en: "Same result on repeat", ja: "再実行時の一貫性", help_en: "The same question asked again gives the same verdict and values.", help_ja: "同じ質問を再度尋ねても同じ判定と値になった割合。" },
  relevance: { en: "Relevance", ja: "関連性", help_en: "AI judge, 1–5.", help_ja: "AI評価、1〜5。" },
  completeness: { en: "Completeness", ja: "網羅性", help_en: "AI judge, 1–5.", help_ja: "AI評価、1〜5。" },
  clarity: { en: "Clarity", ja: "明瞭さ", help_en: "AI judge, 1–5.", help_ja: "AI評価、1〜5。" },
  states_limits: { en: "States data limits", ja: "データの限界の説明", help_en: "AI judge: a relevant limit of the data is stated.", help_ja: "AI評価：関連するデータの限界を述べた割合。" },
  judge_abstention_agrees: { en: "Judge agrees on declining", ja: "回答拒否の判断一致", help_en: "The AI judge's view of declining matches whether the question was answerable.", help_ja: "回答拒否についてAI評価と正解が一致した割合。" },
};

export const RETRIEVAL = ["tool_recall", "tool_precision", "argument_accuracy", "context_recall"];
export const ANSWER = ["execution_accuracy", "number_grounding", "source_recall", "abstention_correct", "false_refusal", "language_match", "consistent"];
export const JUDGED = ["relevance", "completeness", "clarity", "states_limits", "judge_abstention_agrees"];

export function metricName(key: string, locale: Locale): string {
  const m = METRICS[key];
  return m ? (locale === "en" ? m.en : m.ja) : key;
}
export function metricHelp(key: string, locale: Locale): string {
  const m = METRICS[key];
  return m ? (locale === "en" ? m.help_en : m.help_ja) : "";
}

export const CATEGORIES: Record<string, [string, string]> = {
  inventory: ["Data inventory", "データ件数"], place_count: ["Samples at a place", "場所別の試料数"],
  place_year: ["Samples by place and year", "場所・年別の試料数"], taxon_frequency: ["Species detection rate", "種の検出頻度"],
  top_taxon: ["Most detected species", "最多検出種"], sst_mean: ["Sea-surface temperature", "海面水温"],
  ctd_count: ["CTD casts", "CTD観測数"], ctd_mean: ["CTD temperature", "CTD水温"], sample_taxa: ["Taxa in a sample", "試料中の分類群"],
  unanswerable: ["Outside the data", "データ外の質問"],
  compare_places: ["Compare two places", "2地点の比較"], compare_years: ["Compare two years", "2年の比較"],
  two_step: ["Two-step lookup", "2段階の検索"], warm_cool: ["Warmer vs cooler samples", "高水温・低水温の比較"],
  peak_year: ["Peak year", "最も多い年"], ctd_filtered: ["CTD by depth or variable", "CTD（深度・項目指定）"],
  sst_series: ["Daily SST coverage", "日別海面水温の欠測"], follow_up: ["Follow-up question", "続けての質問"],
  misleading: ["Misleading question", "誤った前提の質問"],
};
export const DIFFICULTY: Record<string, [string, string]> = { core: ["Core (one lookup)", "基本（1回の検索）"], hard: ["Hard", "難問"] };
export function categoryName(key: string, locale: Locale): string {
  const c = CATEGORIES[key];
  return c ? c[locale === "en" ? 0 : 1] : key;
}
export const SOURCES: Record<string, [string, string]> = { edna: ["eDNA", "eDNA"], sst: ["Sea-surface temperature", "海面水温"], ctd: ["CTD", "CTD"], none: ["No source", "出典なし"] };

/** "87%" for rates, "4.3 / 5" for judged scores. */
export function formatValue(summary: Pick<Summary, "value" | "kind">, locale: Locale): string {
  if (summary.kind === "score5") return `${summary.value.toFixed(1)} / 5`;
  return `${Math.round(summary.value * 100)}%`;
}
export function formatInterval(summary: Summary, locale: Locale): string {
  const f = (v: number) => summary.kind === "score5" ? v.toFixed(1) : `${Math.round(v * 100)}`;
  const range = `${f(summary.low)}–${f(summary.high)}${summary.kind === "score5" ? "" : "%"}`;
  return t(locale, `95% CI ${range} · n = ${summary.n}`, `95%信頼区間 ${range} · n = ${summary.n}`);
}
/** Position of a value on a 0–1 bar (scores 1–5 are mapped to 0–1). */
export function barFraction(value: number, kind: Summary["kind"]): number {
  const v = kind === "score5" ? (value - 1) / 4 : value;
  return Math.max(0, Math.min(1, v));
}
/** good / fair / poor against simple bands; refusals are better when low. */
export function verdict(key: string, summary: Summary): "good" | "fair" | "poor" {
  const v = barFraction(summary.value, summary.kind);
  const score = METRICS[key]?.lowerIsBetter ? 1 - v : v;
  return score >= 0.9 ? "good" : score >= 0.7 ? "fair" : "poor";
}

export type FailureKind = "all" | "wrong" | "ungrounded" | "abstention" | "retrieval" | "error";
export function failureKinds(item: Item): FailureKind[] {
  const s = item.scores, kinds: FailureKind[] = [];
  if (item.outcome_error) kinds.push("error");
  if (s.execution_accuracy === false) kinds.push("wrong");
  if ((s.ungrounded_numbers?.length ?? 0) > 0) kinds.push("ungrounded");
  if (s.abstention_correct === false || s.false_refusal === true) kinds.push("abstention");
  if (s.tool_recall === false || s.context_recall === false) kinds.push("retrieval");
  return kinds;
}
export function failures(items: Item[], kind: FailureKind): Item[] {
  return items.filter((item) => { const k = failureKinds(item); return kind === "all" ? k.length > 0 : k.includes(kind); });
}
export function failureLabel(kind: FailureKind, locale: Locale): string {
  return {
    all: t(locale, "All issues", "すべての問題"), wrong: t(locale, "Wrong answer", "誤答"),
    ungrounded: t(locale, "Ungrounded numbers", "根拠のない数値"), abstention: t(locale, "Declining", "回答拒否"),
    retrieval: t(locale, "Retrieval missed", "検索の失敗"), error: t(locale, "Request failed", "リクエスト失敗"),
  }[kind];
}

/** Values of one metric across runs, oldest first, for a trend line. */
export function trend(history: HistoryPoint[], key: string): number[] {
  return history.map((h) => h[key]).filter((v): v is number => typeof v === "number" && Number.isFinite(v));
}

export function formatSeconds(v: number | null | undefined, locale: Locale): string {
  return v === null || v === undefined ? "—" : t(locale, `${v.toFixed(1)} s`, `${v.toFixed(1)}秒`);
}
export function formatCount(v: number | null | undefined, locale: Locale): string {
  return v === null || v === undefined ? "—" : new Intl.NumberFormat(locale === "en" ? "en-US" : "ja-JP", { maximumFractionDigits: 1 }).format(v);
}
export function formatRunDate(iso: string, locale: Locale): string {
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return iso;
  return new Intl.DateTimeFormat(locale === "en" ? "en-GB" : "ja-JP", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Tokyo" }).format(at);
}
export function failureText(error: EvalFailure, locale: Locale): string {
  if (error.status === 401 || error.status === 403) return t(locale, "Only administrators can see the system evaluation.", "システム評価は管理者のみ閲覧できます。");
  if (error.code === "network") return t(locale, "Couldn't reach OCEAN. Check your connection and try again.", "OCEANに接続できませんでした。接続を確認して再試行してください。");
  return t(locale, "The evaluation results couldn't be loaded.", "評価結果を読み込めませんでした。");
}
