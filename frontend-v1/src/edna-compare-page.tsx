"use client";
/** Compare two eDNA sites, or two taxa, side by side. Built from the same data as the site and taxon pages; no model involved. */
import { useMemo, useState, type ReactNode } from "react";
import type { CatalogueClient } from "./catalogue-service";
import { PairColumns } from "./edna-charts";
import { calendarMonths, compareSiteTaxa, compareTaxonSites, contains, countGroups, FEW_SAMPLES, pairShares, siteCautions, type Cell, type CompareRow, type Group, type SiteCaution } from "./edna-compare";
import { compareUrl, matches, monthName, number, percent, rankLabel, say, siteUrl, span, taxonUrl, type EdnaSitePage, type EdnaTaxonPage } from "./edna-model";
import { Back, Limits, link, NameNote, SearchBox, Status, useLoad, type Go } from "./edna-pages";
import type { Locale } from "./model";

type Of = "sites" | "taxa";
const ROWS = 100;

export function EdnaCompare({ client, locale, go, of, a, b }: { client: CatalogueClient; locale: Locale; go: Go; of: Of; a: string | null; b: string | null }) {
  const sites = of === "sites";
  const names = useLoad<string[]>(sites
    ? client.ednaSites && (async (s) => (await client.ednaSites!(s)).sites.map((r) => r.id))
    : client.ednaTaxa && (async (s) => (await client.ednaTaxa!(s)).taxa.map((r) => r.name)), "names");
  const options = names.status === "ready" ? names.value : [];
  return <section className="catalogue-home ep-page" aria-label={say(locale, "Compare eDNA results", "環境DNAの結果を比較")}>
    <Back go={go} url="/?view=catalogue" label={say(locale, "Context Catalog", "コンテキストカタログ")} />
    <header className="cd-heading"><h1>{sites ? say(locale, "Compare two sites", "2つの地点を比較") : say(locale, "Compare two taxa", "2つの分類群を比較")}</h1>
      <p>{sites ? say(locale, "See which fish were detected at each site, and how often.", "それぞれの地点で検出された魚と、その頻度を比べます。")
        : say(locale, "See when and where each one was detected, and how often.", "それぞれがいつ、どこで、どのくらいの頻度で検出されたかを比べます。")}</p></header>
    <nav className="cmp-kind" aria-label={say(locale, "What to compare", "比較する対象")}>
      {(["sites", "taxa"] as const).map((k) => <a key={k} href={compareUrl(k)} aria-current={k === of ? "page" : undefined}
        onClick={(e) => { if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; e.preventDefault(); if (k !== of) go(compareUrl(k)); }}>
        {k === "sites" ? say(locale, "Sites", "地点") : say(locale, "Species and other taxa", "種とその他の分類群")}</a>)}
    </nav>
    {names.status === "loading" || names.status === "ready" ? <div className="cmp-pickers">
      <datalist id="cmp-options">{options.map((n) => <option key={n} value={n} />)}</datalist>
      {(["a", "b"] as const).map((side) => <Picker key={`${side}:${side === "a" ? a : b}`} side={side} value={side === "a" ? a : b} options={options} of={of} locale={locale}
        onPick={(v) => go(side === "a" ? compareUrl(of, v, b) : compareUrl(of, a, v))} />)}
    </div> : <Status state={names} locale={locale} missing="" />}
    {!a || !b ? <p className="ep-more">{sites ? say(locale, "Choose two sites to compare.", "比較する地点を2つ選んでください。") : say(locale, "Choose two taxa to compare.", "比較する分類群を2つ選んでください。")}</p>
      : a === b ? <p className="ep-more" role="status">{say(locale, "Both sides are the same. Choose a different one to compare.", "両方とも同じものが選ばれています。別のものを選んでください。")}</p>
      : sites ? <SitesResult key={`${a}\n${b}`} client={client} locale={locale} go={go} a={a} b={b} /> : <TaxaResult key={`${a}\n${b}`} client={client} locale={locale} go={go} a={a} b={b} />}
  </section>;
}

function Picker({ side, value, options, of, locale, onPick }: { side: "a" | "b"; value: string | null; options: string[]; of: Of; locale: Locale; onPick: (v: string) => void }) {
  const [text, setText] = useState(value ?? "");
  const [unknown, setUnknown] = useState(false);
  const find = (v: string) => options.find((o) => o.toLowerCase() === v.trim().toLowerCase());
  const commit = (v: string) => { const hit = find(v); if (hit && hit !== value) onPick(hit); setUnknown(Boolean(v.trim()) && !hit && options.length > 0); };
  const n = side === "a" ? 1 : 2;
  const label = of === "sites" ? say(locale, `Site ${n}`, `地点${n}`) : say(locale, `Taxon ${n}`, `分類群${n}`);
  return <div className="cmp-picker"><label htmlFor={`cmp-${side}`}><Swatch side={side} />{label}</label>
    <input id={`cmp-${side}`} type="text" list="cmp-options" autoComplete="off" value={text} aria-invalid={unknown || undefined} aria-describedby={unknown ? `cmp-${side}-help` : undefined}
      placeholder={of === "sites" ? say(locale, "Type a site name", "地点名を入力") : say(locale, "Type a scientific name", "学名を入力")}
      onChange={(e) => {
        const v = e.target.value; setText(v); setUnknown(false);
        // Picking a suggestion replaces the text in one go; typed names wait for Enter, so "Takifugu" doesn't win over "Takifugu niphobles".
        const type = (e.nativeEvent as InputEvent).inputType;
        if ((!type || type === "insertReplacementText") && options.includes(v)) commit(v);
      }}
      onKeyDown={(e) => { if (e.key === "Enter" && !e.nativeEvent.isComposing) commit(text); }} onBlur={() => commit(text)} />
    {unknown && <p id={`cmp-${side}-help`} className="cmp-help" role="alert">{say(locale, "No exact match. Pick a name from the suggestions.", "一致する名前がありません。候補から選んでください。")}</p>}
  </div>;
}

const Swatch = ({ side }: { side: "a" | "b" }) => <span className={`cmp-key cmp-key-${side}`} aria-hidden="true" />;

function Failure({ state, of, locale }: { state: Parameters<typeof Status>[0]["state"]; of: Of; locale: Locale }) {
  return <Status state={state} locale={locale} missing={of === "sites" ? say(locale, "One of these sites is not in the eDNA data.", "いずれかの地点は環境DNAデータにありません。")
    : say(locale, "One of these taxa is not in the eDNA data.", "いずれかの分類群は環境DNAデータにありません。")} />;
}

function Facts({ head, rows, locale }: { head: [ReactNode, ReactNode]; rows: [string, ReactNode, ReactNode][]; locale: Locale }) {
  return <div className="ep-table-wrap"><table className="ep-table cmp-facts"><thead><tr><th scope="col"><span className="sr-only">{say(locale, "Measure", "項目")}</span></th>
    <th scope="col"><Swatch side="a" />{head[0]}</th><th scope="col"><Swatch side="b" />{head[1]}</th></tr></thead>
    <tbody>{rows.map(([label, x, y]) => <tr key={label}><th scope="row">{label}</th><td>{x}</td><td>{y}</td></tr>)}</tbody></table></div>;
}

function cautionText(c: SiteCaution, locale: Locale): string {
  switch (c.kind) {
    case "few": return say(locale, `${c.site} has only ${c.samples} ${c.samples === 1 ? "sample" : "samples"}, so its percentages are rough and many fish may have been missed.`, `${c.site}のサンプルは${c.samples}件だけです。割合は目安であり、検出されなかった魚も多い可能性があります。`);
    case "season": return c.shared === 0
      ? say(locale, "The two sites were never sampled in the same calendar month, so differences may come from the season.", "2つの地点は同じ月に採水されたことがありません。違いは季節によるものかもしれません。")
      : say(locale, "The two sites were mostly sampled at different times of year, so differences may come from the season.", "2つの地点は主に異なる時期に採水されています。違いは季節によるものかもしれません。");
    case "years": return say(locale, "The two sampling periods don't overlap, so differences may come from changes over time.", "2つの採水期間は重なっていません。違いは時間的な変化によるものかもしれません。");
    case "cut": return say(locale, `Only the ${c.listed} most often detected of ${c.taxa} taxa at ${c.site} are listed. Others are marked as unknown there.`, `${c.site}の${c.taxa}分類群のうち、検出の多い${c.listed}分類群のみを掲載しています。それ以外は「不明」と表示します。`);
  }
}

function SitesResult({ client, locale, go, a, b }: { client: CatalogueClient; locale: Locale; go: Go; a: string; b: string }) {
  const state = useLoad<[EdnaSitePage, EdnaSitePage]>(client.ednaSite && ((s) => Promise.all([client.ednaSite!(a, s), client.ednaSite!(b, s)])), "pair");
  if (state.status !== "ready") return <Failure state={state} of="sites" locale={locale} />;
  return <SitesView a={state.value[0]} b={state.value[1]} locale={locale} go={go} />;
}

function SitesView({ a, b, locale, go }: { a: EdnaSitePage; b: EdnaSitePage; locale: Locale; go: Go }) {
  const rows = useMemo(() => compareSiteTaxa(a, b), [a, b]);
  const cautions = siteCautions(a, b), x = calendarMonths(a), y = calendarMonths(b);
  return <>
    {cautions.length > 0 && <div className="cd-warning" role="note"><strong>{say(locale, "Compare with care", "比較の際の注意")}</strong><ul className="cmp-cautions">{cautions.map((c) => { const t = cautionText(c, locale); return <li key={t}>{t}</li>; })}</ul></div>}
    <Facts locale={locale} head={[link(go, siteUrl(a.id), a.name), link(go, siteUrl(b.id), b.name)]} rows={[
      [say(locale, "Samples", "サンプル"), number(a.samples, locale), number(b.samples, locale)],
      [say(locale, "Taxa detected", "検出された分類群"), number(a.taxa, locale), number(b.taxa, locale)],
      [say(locale, "Sampled", "採水期間"), span(a.first, a.last, locale), span(b.first, b.last, locale)],
      [say(locale, "Project", "プロジェクト"), a.projects.join(", ") || "—", b.projects.join(", ") || "—"]]} />
    <p className="ep-note">{say(locale, "More samples find more taxa, so the number of taxa alone doesn't show which site is richer. The table below compares the share of samples instead. A detection means DNA was found, not how many fish were there; no detection doesn't prove a fish was absent.",
      "サンプルが多いほど多くの分類群が見つかるため、分類群の数だけではどちらの地点が豊かかは分かりません。下の表ではサンプルに占める割合を比べています。検出はDNAが見つかったことを示し、魚の数ではありません。検出されなくても、いなかったとは限りません。")}</p>
    <section className="ch-panel"><h2>{say(locale, "Samples by month (all years)", "月別のサンプル数（全年）")}</h2>
      <PairColumns locale={locale} names={[a.name, b.name]} title={say(locale, "Samples taken in each calendar month", "各月に採取したサンプル数")} format={(v) => number(v ?? 0, locale)}
        columns={x.map((n, i) => ({ key: String(i), label: monthName(i + 1, locale), a: n, b: y[i] }))} /></section>
    <section className="ch-panel"><h2>{say(locale, "Taxa detected", "検出された分類群")}</h2><NameNote locale={locale} />
      <PairTable rows={rows} names={[a.name, b.name]} of="sites" locale={locale} go={go} /></section>
    <Limits page={a} locale={locale} />
  </>;
}

function TaxaResult({ client, locale, go, a, b }: { client: CatalogueClient; locale: Locale; go: Go; a: string; b: string }) {
  const state = useLoad<[EdnaTaxonPage, EdnaTaxonPage]>(client.ednaTaxon && ((s) => Promise.all([client.ednaTaxon!(a, s), client.ednaTaxon!(b, s)])), "pair");
  if (state.status !== "ready") return <Failure state={state} of="taxa" locale={locale} />;
  return <TaxaView a={state.value[0]} b={state.value[1]} locale={locale} go={go} />;
}

function TaxaView({ a, b, locale, go }: { a: EdnaTaxonPage; b: EdnaTaxonPage; locale: Locale; go: Go }) {
  const rows = useMemo(() => compareTaxonSites(a, b), [a, b]);
  const nested = contains(a, b);
  const total = (p: EdnaTaxonPage) => `${number(p.samples_detected, locale)} / ${number(p.samples_total, locale)} (${percent(p.share, locale)})`;
  const name = (p: EdnaTaxonPage) => link(go, taxonUrl(p.name), <span className="ep-sci">{p.name}</span>);
  const chart = (pairs: ReturnType<typeof pairShares>, label: (k: string) => string, title: string) => <PairColumns locale={locale} names={[a.name, b.name]} title={title} format={(v) => percent(v, locale)} max={1} sci
    columns={pairs.map((p) => ({ key: p.key, label: label(p.key), a: p.a.share, b: p.b.share, n: p.a.samples }))} />;
  return <>
    {nested && <p className="cd-warning" role="note">{say(locale, `${nested.narrow} belongs to ${nested.broad}. ANEMONE names each detection at the most exact rank it could, so ${nested.broad} here means detections not identified further, which could include ${nested.narrow}.`,
      `${nested.narrow}は${nested.broad}に含まれます。ANEMONEは同定できた最も細かい階級で名前を付けるため、ここでの${nested.broad}はそれ以上同定できなかった検出を指し、${nested.narrow}を含む可能性があります。`)}</p>}
    <Facts locale={locale} head={[name(a), name(b)]} rows={[
      [say(locale, "Rank", "階級"), rankLabel(a.rank, locale), rankLabel(b.rank, locale)],
      [say(locale, "Family", "科"), a.family ?? "—", b.family ?? "—"],
      [say(locale, "Samples with it", "検出サンプル"), total(a), total(b)],
      [say(locale, "Sites", "地点"), number(a.sites, locale), number(b.sites, locale)],
      [say(locale, "Detected", "検出期間"), span(a.first, a.last, locale), span(b.first, b.last, locale)]]} />
    <p className="ep-note">{say(locale, "Both are counted over the same samples. A detection means DNA was found, not how many fish were there, so a higher share doesn't mean more fish.",
      "どちらも同じサンプルで数えています。検出はDNAが見つかったことを示し、魚の数ではありません。割合が高くても魚が多いとは限りません。")}</p>
    <NameNote locale={locale} />
    <div className="ch-visuals">
      <section className="ch-panel"><h2>{say(locale, "By year", "年別")}</h2>{chart(pairShares(a.by_year, b.by_year, "year"), (k) => k, say(locale, "Share of samples with each taxon, by year", "各分類群が検出されたサンプルの割合（年別）"))}</section>
      <section className="ch-panel"><h2>{say(locale, "By month (all years)", "月別（全年）")}</h2>{chart(pairShares(a.by_month, b.by_month, "month"), (k) => monthName(Number(k), locale), say(locale, "Share of samples with each taxon, by calendar month", "各分類群が検出されたサンプルの割合（月別）"))}</section>
    </div>
    <section className="ch-panel"><h2>{say(locale, "Where they were detected", "検出された場所")}</h2>
      <PairTable rows={rows} names={[a.name, b.name]} of="taxa" locale={locale} go={go} /></section>
    <Limits page={a} locale={locale} />
  </>;
}

function Share({ cell, side, locale }: { cell: Cell | null; side: "a" | "b"; locale: Locale }) {
  if (!cell) return <td className="num">{say(locale, "Unknown", "不明")}</td>;
  return <td className="num"><span className="cmp-bar" aria-hidden="true"><span className={`cmp-fill-${side}`} style={{ width: `${(cell.share ?? 0) * 100}%` }} /></span>
    {percent(cell.share, locale)} <span className="cmp-n">{number(cell.detected, locale)} / {number(cell.samples, locale)}</span></td>;
}

/** The comparison itself: one row per taxon (or site), largest difference first, with the sample counts beside each share. */
function PairTable({ rows, names, of, locale, go }: { rows: CompareRow[]; names: [string, string]; of: Of; locale: Locale; go: Go }) {
  const [query, setQuery] = useState("");
  const [group, setGroup] = useState<Group | "all">("all");
  const [all, setAll] = useState(false);
  const counts = countGroups(rows);
  const shown = rows.filter((r) => (group === "all" || r.group === group) && matches(`${r.key} ${r.family ?? ""}`, query));
  const sites = of === "sites";
  const label: Record<Group | "all", string> = { all: say(locale, "All", "すべて"), both: say(locale, "Both", "両方"),
    a: say(locale, `Only ${names[0]}`, `${names[0]}のみ`), b: say(locale, `Only ${names[1]}`, `${names[1]}のみ`), unknown: say(locale, "Unknown", "不明") };
  const limit = all ? shown.length : ROWS;
  return <>
    <div className="cmp-filters" role="group" aria-label={say(locale, "Show", "表示")}>{(["all", "both", "a", "b", "unknown"] as const).filter((g) => g !== "unknown" || counts.unknown > 0).map((g) =>
      <button key={g} type="button" aria-pressed={group === g} onClick={() => { setGroup(g); setAll(false); }}>{label[g]} <span>{number(g === "all" ? rows.length : counts[g], locale)}</span></button>)}</div>
    <div className="cmp-search"><SearchBox value={query} onChange={setQuery} label={sites ? say(locale, "Search by scientific name or family", "学名・科名で検索") : say(locale, "Search sites by name", "地点名で検索")} /></div>
    {shown.length ? <div className="ep-table-wrap"><table className="ep-table cmp-table">
      <caption>{say(locale, "Share of samples with a detection, largest difference first.", "検出があったサンプルの割合（差の大きい順）。")}{!sites && say(locale, ` Sites with fewer than ${FEW_SAMPLES} samples come last.`, `サンプルが${FEW_SAMPLES}件未満の地点は最後に並べています。`)}</caption>
      <thead><tr><th scope="col">{sites ? say(locale, "Scientific name", "学名") : say(locale, "Site", "地点")}</th>{names.map((n, i) => <th key={n} scope="col" className="num"><Swatch side={i ? "b" : "a"} /><span className={sites ? undefined : "ep-sci"}>{n}</span></th>)}</tr></thead>
      <tbody>{shown.slice(0, limit).map((r) => <tr key={r.key}><td>{sites ? <>{link(go, taxonUrl(r.key), <span className="ep-sci">{r.key}</span>)}{r.rank && r.rank !== "species" && <span className="ep-rank">{rankLabel(r.rank, locale)}</span>}</> : link(go, siteUrl(r.key), r.key)}</td>
        <Share cell={r.a} side="a" locale={locale} /><Share cell={r.b} side="b" locale={locale} /></tr>)}</tbody></table></div>
      : <p className="ep-more">{say(locale, "Nothing matches this filter.", "条件に一致するものはありません。")}</p>}
    {shown.length > limit && <p className="ep-more cmp-search">{say(locale, `Showing ${ROWS} of ${number(shown.length, locale)}.`, `${number(shown.length, locale)} 件中 ${ROWS} 件を表示。`)} <button type="button" className="text-button" onClick={() => setAll(true)}>{say(locale, "Show all", "すべて表示")}</button></p>}
  </>;
}
