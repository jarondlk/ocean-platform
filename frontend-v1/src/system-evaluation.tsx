"use client";

import { Fragment, useCallback, useEffect, useMemo, useState } from "react";
import { RefreshCw } from "lucide-react";
import type { Fetcher } from "./runtime";
import type { Locale } from "./model";
import {
  ANSWER, barFraction, categoryName, createEvaluationClient, DIFFICULTY, failureKinds, failureLabel, failures, failureText, formatCount,
  formatInterval, formatRunDate, formatSeconds, formatValue, JUDGED, metricHelp, metricName, RETRIEVAL, SOURCES, trend, verdict,
  type EvalFailure, type Evaluation, type FailureKind, type Item, type Summary,
} from "./system-evaluation-model";
import { PeopleAdmin } from "./people-admin";
import "./people-admin.css";
import "./system-evaluation.css";

const t = (locale: Locale, en: string, ja: string) => locale === "en" ? en : ja;
type Tab = "people" | "evaluation";
const tabFromHash = (): Tab => typeof window !== "undefined" && window.location.hash === "#evaluation" ? "evaluation" : "people";

/** The administration destination: people and access, and the system evaluation. */
export function AdminArea({ locale, fetcher, onAccessLost }: { locale: Locale; fetcher: Fetcher; onAccessLost?: () => void }) {
  const [tab, setTab] = useState<Tab>("people");
  useEffect(() => {
    const sync = () => setTab(tabFromHash());
    sync();
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);
  const choose = (next: Tab) => {
    setTab(next);
    const url = new URL(window.location.href);
    url.hash = next === "evaluation" ? "evaluation" : "";
    window.history.replaceState(window.history.state, "", url.toString());
  };
  const tabs: [Tab, string][] = [["people", t(locale, "People & access", "メンバーとアクセス")], ["evaluation", t(locale, "System evaluation", "システム評価")]];
  return <div className="admin-area">
    <nav className="admin-tabs" role="tablist" aria-label={t(locale, "Administration", "管理")}>
      {tabs.map(([key, label]) => <button key={key} role="tab" id={`admin-tab-${key}`} aria-selected={tab === key} aria-controls={`admin-panel-${key}`}
        className={tab === key ? "is-active" : ""} onClick={() => choose(key)}>{label}</button>)}
    </nav>
    <div role="tabpanel" id={`admin-panel-${tab}`} aria-labelledby={`admin-tab-${tab}`}>
      {tab === "people" ? <PeopleAdmin locale={locale} fetcher={fetcher} onAccessLost={onAccessLost} />
        : <SystemEvaluation locale={locale} fetcher={fetcher} onAccessLost={onAccessLost} />}
    </div>
  </div>;
}

type Load = { status: "loading" } | { status: "failed"; error: EvalFailure } | { status: "empty" } | { status: "ready"; evaluation: Evaluation };

export function SystemEvaluation({ locale, fetcher, onAccessLost }: { locale: Locale; fetcher: Fetcher; onAccessLost?: () => void }) {
  const client = useMemo(() => createEvaluationClient(fetcher), [fetcher]);
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const refresh = useCallback(async () => {
    const result = await client.latest();
    if (!result.ok) {
      if (result.error.status === 401 || result.error.status === 403) onAccessLost?.();
      setLoad({ status: "failed", error: result.error });
    } else setLoad(result.value ? { status: "ready", evaluation: result.value } : { status: "empty" });
  }, [client, onAccessLost]);
  useEffect(() => { void refresh(); }, [refresh]);

  if (load.status === "loading") return <section className="sys-eval"><Heading locale={locale} /><p className="pa-muted" role="status">{t(locale, "Loading evaluation…", "読み込み中…")}</p></section>;
  if (load.status === "failed") return <section className="sys-eval"><Heading locale={locale} />
    <div className="pa-panel pa-failed" role="alert"><p>{failureText(load.error, locale)}</p>
      <button className="button secondary" onClick={() => { setLoad({ status: "loading" }); void refresh(); }}><RefreshCw size={15} />{t(locale, "Try again", "再試行")}</button></div></section>;
  if (load.status === "empty") return <section className="sys-eval"><Heading locale={locale} />
    <div className="pa-panel"><p className="pa-muted">{t(locale, "No evaluation has been run yet. Run it with:", "評価はまだ実行されていません。次のコマンドで実行します：")}</p>
      <code className="se-code">python -m evaluation.system.run</code></div></section>;

  const e = load.evaluation, p = e.summary.primary, ops = e.summary.operations;
  return <section className="sys-eval" aria-labelledby="se-title">
    <Heading locale={locale} evaluation={e} />
    <MetricPanel locale={locale} title={t(locale, "Retrieval", "検索（ツール利用）")}
      note={t(locale, "Did the assistant fetch the right data with the right filters?", "正しいデータを正しい条件で取得できたか。")}
      keys={RETRIEVAL} table={p} history={e.history} />
    <MetricPanel locale={locale} title={t(locale, "Answers", "回答")}
      note={t(locale, "Checked against values computed directly from the data, without any model.", "データから直接計算した正解値と、モデルを使わずに照合。")}
      keys={ANSWER} table={p} history={e.history} />
    <div className="pa-panel">
      <h2>{t(locale, "Speed and cost", "速度とコスト")}</h2>
      <dl className="se-ops">
        <div><dt>{t(locale, "Median answer time", "回答時間（中央値）")}</dt><dd>{formatSeconds(ops.latency_p50, locale)}</dd></div>
        <div><dt>{t(locale, "95th percentile", "95パーセンタイル")}</dt><dd>{formatSeconds(ops.latency_p95, locale)}</dd></div>
        <div><dt>{t(locale, "Tool calls per answer", "回答あたりのツール呼び出し")}</dt><dd>{formatCount(ops.tool_calls_mean, locale)}</dd></div>
        <div><dt>{t(locale, "Failed requests", "失敗したリクエスト")}</dt><dd>{formatCount(ops.errors, locale)} / {formatCount(ops.questions, locale)}</dd></div>
        <div><dt>{t(locale, "Tool errors", "ツールのエラー")}</dt><dd>{formatCount(ops.tool_errors, locale)}</dd></div>
        <div><dt>{t(locale, "Tokens (in / out)", "トークン（入力／出力）")}</dt><dd>{formatCount(ops.input_tokens, locale)} / {formatCount(ops.output_tokens, locale)}</dd></div>
      </dl>
    </div>
    <MetricPanel locale={locale} secondary title={t(locale, "AI-judged quality (secondary)", "AIによる品質評価（参考）")}
      note={t(locale, `Scored by ${e.run.judge_model ?? "a model"} against a fixed rubric. Opinions of a model, not measurements; use alongside the checks above.`,
        `${e.run.judge_model ?? "モデル"}が固定の基準で採点。測定値ではなくモデルの判断なので、上の検証と併せて参照してください。`)}
      keys={JUDGED} table={e.summary.judged} history={e.history} />
    <Breakdowns locale={locale} evaluation={e} />
    <Failures locale={locale} items={e.items} />
    <Method locale={locale} evaluation={e} />
  </section>;
}

function Heading({ locale, evaluation }: { locale: Locale; evaluation?: Evaluation }) {
  const r = evaluation?.run;
  return <header className="pa-heading">
    <h1 id="se-title">{t(locale, "System evaluation", "システム評価")}</h1>
    {r ? <p>{t(locale,
      `${formatRunDate(evaluation!.generated_at, locale)} · ${evaluation!.summary.operations.questions ?? r.questions.count} questions · ${r.model} · code ${r.revision}${r.dirty ? " (modified)" : ""}`,
      `${formatRunDate(evaluation!.generated_at, locale)} · 質問${evaluation!.summary.operations.questions ?? r.questions.count}件 · ${r.model} · コード ${r.revision}${r.dirty ? "（変更あり）" : ""}`)}
      {r.limited && <strong className="se-flag">{t(locale, " · partial run", " · 一部のみ")}</strong>}</p>
      : <p>{t(locale, "How well OCEAN finds data and answers, measured without expert review.", "OCEANのデータ検索と回答の品質を、専門家の確認なしで測定します。")}</p>}
  </header>;
}

function MetricPanel({ locale, title, note, keys, table, history, secondary }: {
  locale: Locale; title: string; note: string; keys: string[]; table: Record<string, Summary>; history: Evaluation["history"]; secondary?: boolean;
}) {
  const shown = keys.filter((k) => table[k]);
  return <div className={`pa-panel se-panel${secondary ? " is-secondary" : ""}`}>
    <h2>{title}</h2>
    <p className="pa-muted se-note">{note}</p>
    {shown.length === 0 ? <p className="pa-muted">{t(locale, "Not measured in this run.", "この実行では測定していません。")}</p>
      : <ul className="se-metrics">{shown.map((key) => <Metric key={key} locale={locale} name={key} summary={table[key]} points={trend(history, key)} secondary={secondary} />)}</ul>}
  </div>;
}

function Metric({ locale, name, summary, points, secondary }: { locale: Locale; name: string; summary: Summary; points: number[]; secondary?: boolean }) {
  const level = secondary ? "neutral" : verdict(name, summary);
  const low = barFraction(summary.low, summary.kind), high = barFraction(summary.high, summary.kind), mid = barFraction(summary.value, summary.kind);
  return <li className={`se-metric is-${level}`}>
    <div className="se-metric-head">
      <span className="se-metric-name">{metricName(name, locale)}</span>
      <strong className="se-metric-value">{formatValue(summary, locale)}</strong>
    </div>
    <div className="se-bar" aria-hidden="true">
      <span className="se-ci" style={{ left: `${low * 100}%`, width: `${Math.max(0.5, (high - low) * 100)}%` }} />
      <span className="se-point" style={{ left: `${mid * 100}%` }} />
    </div>
    <small>{formatInterval(summary, locale)}</small>
    <small className="se-help">{metricHelp(name, locale)}</small>
    {points.length >= 2 && <Sparkline points={summary.kind === "score5" ? points.map((v) => (v - 1) / 4) : points} locale={locale} />}
  </li>;
}

function Sparkline({ points, locale }: { points: number[]; locale: Locale }) {
  const w = 120, h = 24, step = w / (points.length - 1);
  const d = points.map((v, i) => `${i ? "L" : "M"}${(i * step).toFixed(1)},${(h - 2 - Math.max(0, Math.min(1, v)) * (h - 4)).toFixed(1)}`).join(" ");
  return <svg className="se-spark" viewBox={`0 0 ${w} ${h}`} width={w} height={h} role="img"
    aria-label={t(locale, `Trend over the last ${points.length} runs`, `直近${points.length}回の推移`)}><path d={d} /></svg>;
}

const BREAKDOWN_COLUMNS = ["tool_recall", "argument_accuracy", "execution_accuracy", "number_grounding"];

function Breakdowns({ locale, evaluation }: { locale: Locale; evaluation: Evaluation }) {
  const hasDifficulty = Object.keys(evaluation.breakdowns.difficulty ?? {}).length > 1;
  const [by, setBy] = useState<"difficulty" | "category" | "lang" | "source">(hasDifficulty ? "difficulty" : "category");
  const rows = Object.entries(evaluation.breakdowns[by] ?? {});
  const label = (key: string) => by === "difficulty" ? (DIFFICULTY[key]?.[locale === "en" ? 0 : 1] ?? key)
    : by === "category" ? categoryName(key, locale)
    : by === "lang" ? (key === "ja" ? t(locale, "Japanese", "日本語") : t(locale, "English", "英語"))
    : (SOURCES[key]?.[locale === "en" ? 0 : 1] ?? key);
  const cell = (summary: unknown, key: string) => {
    if (!summary || typeof summary !== "object") return <td key={key} className="se-na">—</td>;
    const s = summary as Summary;
    return <td key={key} className={`is-${verdict("", s)}`} title={formatInterval(s, locale)}>{formatValue(s, locale)}</td>;
  };
  return <div className="pa-panel">
    <div className="se-panel-head">
      <h2>{t(locale, "Where it does well and where it struggles", "得意な質問と苦手な質問")}</h2>
      <div className="se-segment" role="group" aria-label={t(locale, "Group by", "分類")}>
        {([...(hasDifficulty ? [["difficulty", t(locale, "Difficulty", "難易度")]] as const : []),
          ["category", t(locale, "Question type", "質問の種類")], ["lang", t(locale, "Language", "言語")], ["source", t(locale, "Data source", "データ")]] as const)
          .map(([key, text]) => <button key={key} aria-pressed={by === key} onClick={() => setBy(key)}>{text}</button>)}
      </div>
    </div>
    <div className="se-table-wrap">
      <table className="se-table">
        <thead><tr><th scope="col">{t(locale, "Group", "分類")}</th><th scope="col">n</th>
          {BREAKDOWN_COLUMNS.map((c) => <th key={c} scope="col">{metricName(c, locale)}</th>)}</tr></thead>
        <tbody>{rows.map(([key, row]) => <tr key={key}><th scope="row">{label(key)}</th><td>{row.n}</td>
          {BREAKDOWN_COLUMNS.map((c) => cell(row[c], c))}</tr>)}</tbody>
      </table>
    </div>
  </div>;
}

const KINDS: FailureKind[] = ["all", "wrong", "ungrounded", "retrieval", "abstention", "error"];

function Failures({ locale, items }: { locale: Locale; items: Item[] }) {
  const [kind, setKind] = useState<FailureKind>("all");
  const counts = Object.fromEntries(KINDS.map((k) => [k, failures(items, k).length])) as Record<FailureKind, number>;
  const shown = failures(items, kind);
  return <div className="pa-panel">
    <div className="se-panel-head">
      <h2>{t(locale, `Questions to look at (${counts.all} of ${items.length})`, `確認が必要な質問（${items.length}件中${counts.all}件）`)}</h2>
      <label className="pa-role se-filter"><span className="pa-sr">{t(locale, "Show", "表示")}</span>
        <select value={kind} onChange={(event) => setKind(event.target.value as FailureKind)}>
          {KINDS.filter((k) => k === "all" || counts[k] > 0).map((k) => <option key={k} value={k}>{failureLabel(k, locale)} ({counts[k]})</option>)}
        </select></label>
    </div>
    {shown.length === 0 ? <p className="pa-muted">{t(locale, "Nothing to review.", "確認が必要な質問はありません。")}</p>
      : <ul className="se-items">{shown.slice(0, 60).map((item) => <ItemRow key={item.id} item={item} locale={locale} />)}</ul>}
    {shown.length > 60 && <p className="pa-muted">{t(locale, `Showing the first 60 of ${shown.length}.`, `${shown.length}件中、最初の60件を表示。`)}</p>}
  </div>;
}

function ItemRow({ item, locale }: { item: Item; locale: Locale }) {
  const s = item.scores;
  return <li>
    <details>
      <summary>
        <span className="se-q">{item.question}</span>
        <span className="se-tags">{failureKinds(item).map((k) => <span key={k} className={`se-tag is-${k}`}>{failureLabel(k, locale)}</span>)}
          <span className="se-tag is-cat">{categoryName(item.category, locale)}</span></span>
      </summary>
      <dl className="se-detail">
        {(item.history ?? []).map((turn, i) => <Fragment key={i}>
          <dt>{t(locale, "Asked first", "先に質問")}</dt>
          <dd>{turn}{item.earlier_answers?.[i] && <div className="se-answer se-earlier">{item.earlier_answers[i]}</div>}</dd></Fragment>)}
        <dt>{t(locale, "Expected", "正解")}</dt>
        <dd>{item.answerable ? (item.expected.join(" · ") || "—") : t(locale, "Decline: the data cannot answer this.", "回答不能と答えるべき質問。")}</dd>
        {(s.ungrounded_numbers?.length ?? 0) > 0 && <><dt>{t(locale, "Numbers not in tool results", "ツール結果にない数値")}</dt><dd>{s.ungrounded_numbers!.join(", ")}</dd></>}
        <dt>{t(locale, "Tools called", "呼び出したツール")}</dt>
        <dd>{item.tool_calls.length === 0 ? t(locale, "None", "なし") : <ol className="se-calls">{item.tool_calls.map((c, i) =>
          <li key={i}><code>{c.name}({Object.entries(c.args).map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(", ")})</code>{c.error && <span className="se-err"> {c.error}</span>}</li>)}</ol>}
          {item.expected_tools.length > 0 && <small>{t(locale, `Expected one of: ${item.expected_tools.join(", ")}`, `想定ツール：${item.expected_tools.join(", ")}`)}</small>}</dd>
        {item.outcome_error && <><dt>{t(locale, "Error", "エラー")}</dt><dd className="se-err">{item.outcome_error}</dd></>}
        <dt>{t(locale, "Answer", "回答")}</dt>
        <dd><div className="se-answer">{item.answer || "—"}{item.answer_truncated ? " …" : ""}</div></dd>
        {item.judge?.rationale && <><dt>{t(locale, "AI judge", "AI評価")}</dt>
          <dd>{item.judge.relevance}/{item.judge.completeness}/{item.judge.clarity} · {item.judge.rationale}</dd></>}
        <dt>{t(locale, "Time", "時間")}</dt><dd>{formatSeconds(item.seconds, locale)}</dd>
      </dl>
    </details>
  </li>;
}

function Method({ locale, evaluation }: { locale: Locale; evaluation: Evaluation }) {
  const r = evaluation.run;
  return <details className="pa-panel se-method">
    <summary>{t(locale, "How this is measured", "測定方法")}</summary>
    {locale === "en" ? <>
      <p>Each question is generated from the data tables and its correct answer is computed directly with separate code, never through the assistant's own tools. The real assistant then answers every question with the same model, prompt and tools users get.</p>
      <ul>
        <li><b>Retrieval</b> follows tool-use benchmarks (BFCL, DeepEval tool correctness): was a suitable tool called, with the right place, period, species or sample, and did its results contain the correct values (RAGAS context recall, checked exactly).</li>
        <li><b>Answer correct</b> follows execution accuracy from Text-to-SQL benchmarks (Spider, BIRD): the answer must state every correct value, within a small tolerance for temperatures.</li>
        <li><b>Numbers grounded</b> is a faithfulness check (RAGAS, FActScore style) done without a model: every non-trivial number in the answer must appear in what the tools returned.</li>
        <li><b>Declining</b> uses questions the data cannot answer (forecasts, other regions, other variables) and counts refusals of answerable questions separately.</li>
        <li>Rates show 95% Wilson intervals; averages show 95% bootstrap intervals. Small groups have wide intervals; compare runs only when intervals do not overlap.</li>
        <li><b>AI-judged</b> scores (LLM-as-a-judge, G-Eval style rubric) are secondary and never replace the checks above.</li>
      </ul>
      <p>Questions come in two sets. <b>Core</b> questions need one lookup. <b>Hard</b> questions compare places or years, chain two lookups, filter by depth or variable, follow up on an earlier turn in the same conversation, or rest on a false premise the answer should point out. No question asks the assistant to calculate a new number: every value it must state is one a tool returns.</p>
      <p className="pa-muted">Not measured yet: expert judgement of scientific interpretation, and questions users actually ask.</p>
    </> : <>
      <p>各質問はデータ表から作成し、正解はアシスタントのツールを使わず別のコードで直接計算しています。実際のアシスタント（利用者と同じモデル・指示・ツール）が全質問に回答します。</p>
      <ul>
        <li><b>検索</b>はツール利用ベンチマーク（BFCL、DeepEval）に準拠：適切なツールを、正しい場所・期間・種・試料で呼び、その結果に正解値が含まれたか（RAGASの文脈再現率を厳密照合）。</li>
        <li><b>回答の正解率</b>はText-to-SQLベンチマーク（Spider、BIRD）の実行正解率に準拠：正解の値をすべて示すこと（水温は小さな許容誤差あり）。</li>
        <li><b>数値の根拠</b>はモデルを使わない忠実性検証（RAGAS、FActScore型）：回答中の数値がツール結果に存在するか。</li>
        <li><b>回答拒否</b>はデータで答えられない質問（予報、対象外の地域や変数）で測り、答えられる質問の拒否は別に数えます。</li>
        <li>割合は95% Wilson区間、平均は95%ブートストラップ区間。件数の少ない分類は区間が広くなります。</li>
        <li><b>AI評価</b>（LLM-as-a-judge、G-Eval型の基準）は参考値で、上の検証を置き換えません。</li>
      </ul>
      <p>質問は2種類です。<b>基本</b>は1回の検索で答えられる質問、<b>難問</b>は地点や年の比較、2段階の検索、深度や項目の指定、同じ会話での続けての質問、誤った前提を含む質問です。新しい数値の計算を求める質問はなく、示すべき値はすべてツールが返す値です。</p>
      <p className="pa-muted">未測定：専門家による科学的解釈の評価、実際の利用者の質問。</p>
    </>}
    <p className="pa-muted se-fingerprint">{t(locale, "Question set", "質問セット")} {r.questions.version} · {r.questions.sha256.slice(0, 12)} · {t(locale, "data", "データ")} {r.data_sha256.slice(0, 12)} · {t(locale, "run took", "所要")} {Math.round(r.wall_seconds / 60)} {t(locale, "min", "分")} · {r.host}</p>
  </details>;
}
