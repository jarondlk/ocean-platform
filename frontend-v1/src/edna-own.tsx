"use client";
/** A person's own data on OCEAN's site and species pages: off until they switch it on, always labelled, never added into OCEAN's numbers. */
import { useCallback, useEffect, useState } from "react";
import type { MapPlace } from "./catalogue-map";
import { ShareColumns } from "./edna-charts";
import { formatDay, monthName, mySiteId, number, parseMySite, percent, say, siteUrl, span, type EdnaSitePage, type OwnTaxon } from "./edna-model";
import { link, Status, Wide, type Go, type useLoad } from "./edna-pages";
import type { Locale } from "./model";
import { openElsewhere } from "./page-hooks";
import { datasetUrl, failureText, type Failure, type MyDataClient, type OwnSiteRow } from "./my-data";

const KEY = "ocean:show-my-data";
const remembered = () => { try { return localStorage.getItem(KEY) === "1"; } catch { return false; } };

export type Own = { available: boolean; shown: boolean; failure: Failure | null; sites: OwnSiteRow[]; set: (on: boolean) => void; taxon: (name: string) => () => Promise<OwnTaxon[]> };

/** Whether own data is switched on: one choice for every page, kept in this browser. */
export function useShown(): [boolean, (on: boolean) => void] {
  const [on, setOn] = useState(false);
  useEffect(() => setOn(remembered()), []);
  const set = useCallback((value: boolean) => { setOn(value); try { localStorage.setItem(KEY, value ? "1" : "0"); } catch { /* the choice lasts until the page closes */ } }, []);
  return [on, set];
}

/** The switch's state and the person's sites. Someone without a dataset in use never sees the switch. */
export function useOwn(mine?: MyDataClient): Own {
  const [on, set] = useShown(), [sites, setSites] = useState<OwnSiteRow[]>([]), [failure, setFailure] = useState<Failure | null>(null);
  useEffect(() => {
    setSites([]); setFailure(null);
    if (!mine) return;
    let current = true;
    void mine.sites().then((result) => { if (!current) return; if (result.ok) setSites(result.value); else setFailure(result.reason); });
    return () => { current = false; };
  }, [mine]);
  const taxon = (name: string) => async () => { const result = await mine!.taxon(name); if (result.ok) return result.value; throw new Error(result.reason); };
  return { available: sites.length > 0, shown: on && sites.length > 0, failure: on ? failure : null, sites, set, taxon };
}

export async function openOwnSite(mine: MyDataClient | undefined, id: string): Promise<EdnaSitePage> {
  const own = parseMySite(id)!, result = await mine?.site(own.dataset, own.key);
  if (result?.ok) return result.value;
  throw Object.assign(new Error("site unavailable"), { status_code: !result || result.reason === "missing" ? 404 : 503 });
}

export function OwnSwitch({ own, locale, label }: { own: Pick<Own, "available" | "shown" | "failure" | "set">; locale: Locale; label: string }) {
  // Said only to someone who had it on: for everyone else the page is as before.
  if (own.failure && own.failure !== "access") return <p className="ep-more" role="status">{say(locale, "Your own data couldn't be loaded.", "自分のデータを読み込めませんでした。")} {failureText(own.failure, locale)}</p>;
  if (!own.available) return null;
  return <label className="ep-switch"><input type="checkbox" role="switch" checked={own.shown} onChange={(e) => own.set(e.target.checked)} />{label}</label>;
}

export function OwnSites({ rows, onMap, locale, go }: { rows: OwnSiteRow[]; onMap: number; locale: Locale; go: Go }) {
  return <section className="ch-panel ep-own" aria-labelledby="ep-own-sites"><h2 id="ep-own-sites">{say(locale, "My sites", "自分の地点")}</h2>
    <p className="ep-more">{say(locale, "Only you can see these. They aren't in OCEAN's totals.", "あなただけが見られます。OCEANの合計には含まれません。")}{onMap > 0 && say(locale, " On the map above they are dashed rings.", "上の地図では破線の円で示しています。")}
      {onMap < rows.length && say(locale, ` ${number(rows.length - onMap, locale)} of them ${rows.length - onMap === 1 ? "isn't" : "aren't"} on the map, usually because the file has no coordinates for ${rows.length - onMap === 1 ? "it" : "them"}.`, `うち${number(rows.length - onMap, locale)}地点は、主にファイルに座標がないため、地図に表示されません。`)}</p>
    {rows.length ? <Wide label={say(locale, "My sites", "自分の地点")}><table className="ep-table"><thead><tr><th scope="col">{say(locale, "Site", "地点")}</th><th scope="col" className="num">{say(locale, "Samples", "試料")}</th><th scope="col">{say(locale, "Dataset", "データセット")}</th></tr></thead>
      <tbody>{rows.map((s) => <tr key={`${s.dataset}:${s.key}`}><td>{link(go, siteUrl(mySiteId(s.dataset, s.key)), s.site)}</td><td className="num">{number(s.samples, locale)}</td><td>{link(openElsewhere, datasetUrl(s.dataset), s.dataset_name)}</td></tr>)}</tbody></table></Wide>
      : <p className="ep-more">{say(locale, "None of your sites matches this search.", "検索に一致する自分の地点はありません。")}</p>}</section>;
}

/** Where the numbers come from and what to keep in mind. */
export function OwnSource({ dataset, name, method, collectedBy, unmatched, locale }: { dataset: string; name: string; method: string; collectedBy: string; unmatched: number; locale: Locale }) {
  return <div className="ep-note"><p>{say(locale, "From your dataset ", "データセット：")}{link(openElsewhere, datasetUrl(dataset), name)}{say(locale, ". Only you can see it, and OCEAN hasn't reviewed it.", "。あなただけが見られます。OCEANの確認は受けていません。")}</p>
    {collectedBy && <p>{say(locale, "Collected by: ", "採取者・機関：")}{collectedBy}</p>}
    <p>{say(locale, "Method: ", "方法：")}{method || say(locale, "not recorded", "記録なし")}</p>
    {unmatched > 0 && <p>{say(locale, `${number(unmatched, locale)} ${unmatched === 1 ? "name isn't" : "names aren't"} matched to OCEAN's. `, `OCEANの種名と一致していない名前が${number(unmatched, locale)}件あります。`)}{link(openElsewhere, datasetUrl(dataset), say(locale, "Check the names", "種名を確認"))}</p>}</div>;
}

export function ownPlaces(datasets: readonly OwnTaxon[], locale: Locale): MapPlace[] {
  return datasets.flatMap((d) => d.sites.filter((s) => s.lat != null && s.lon != null).map((s) => ({ lat: s.lat!, lon: s.lon!, family: "edna_metabarcoding" as const, own: true, key: mySiteId(d.dataset, s.key),
    label: say(locale, `${s.site} (my data): detected in ${s.detected} of ${s.samples} samples`, `${s.site}（マイデータ）：${s.samples} 試料中 ${s.detected} で検出`) })));
}

/** One taxon in the person's datasets, each on its own: surveys with different methods are never added up. */
export function MyTaxon({ name, state, locale, go }: { name: string; state: ReturnType<typeof useLoad<OwnTaxon[]>>; locale: Locale; go: Go }) {
  return <section className="ch-panel ep-own" aria-labelledby="ep-own-taxon"><h2 id="ep-own-taxon">{say(locale, "In my data", "自分のデータ")}</h2>
    {state.status !== "ready" ? <Status state={state} locale={locale} missing="" /> : <>
      <p className="ep-more">{say(locale, "Not included in OCEAN's numbers. Differences can come from the methods, not only from the fish.", "OCEANの数値には含まれません。違いは魚だけでなく、方法の違いによる可能性があります。")}</p>
      {state.value.map((d) => <div key={d.dataset} className="ep-own-set"><h3>{d.dataset_name}</h3>
        <p>{d.detected ? say(locale, `Detected in ${number(d.detected, locale)} of ${number(d.samples, locale)} samples (${percent(d.share, locale)}).`, `${number(d.samples, locale)} 試料中 ${number(d.detected, locale)} で検出（${percent(d.share, locale)}）。`)
          : say(locale, `Not detected in ${number(d.samples, locale)} ${d.samples === 1 ? "sample" : "samples"}. That doesn't prove it was absent.`, `${number(d.samples, locale)} 試料で検出なし。いなかったことを示すものではありません。`)}</p>
        {d.detected > 0 && <><Wide label={d.dataset_name}><table className="ep-table"><thead><tr><th scope="col">{say(locale, "My site", "自分の地点")}</th><th scope="col" className="num">{say(locale, "Samples with it", "検出試料")}</th><th scope="col">{say(locale, "First and last detected", "初検出・最終検出")}</th></tr></thead>
          <tbody>{d.sites.map((s) => <tr key={s.key}><td>{link(go, siteUrl(mySiteId(d.dataset, s.key)), s.site)}</td><td className="num">{number(s.detected, locale)} / {number(s.samples, locale)} ({percent(s.share, locale)})</td><td>{span(s.first, s.last, locale)}</td></tr>)}</tbody></table></Wide>
          <ShareColumns locale={locale} title={say(locale, `Share of samples with ${name} in ${d.dataset_name}, by calendar month`, `${d.dataset_name}で${name}が検出された試料の割合（月別）`)}
            columns={Array.from({ length: 12 }, (_, i) => ({ key: String(i + 1), label: monthName(i + 1, locale), ...(d.by_month.find((r) => r.month === i + 1) ?? { samples: 0, detected: 0, share: null }) }))} /></>}
        <OwnSource dataset={d.dataset} name={d.dataset_name} method={d.method} collectedBy={d.collected_by} unmatched={d.unmatched} locale={locale} /></div>)}</>}
  </section>;
}

/** The person's temperature loggers at a site of theirs, for the days sampled there. Says which logger and why it is shown. */
export function OwnLoggers({ page, locale }: { page: EdnaSitePage; locale: Locale }) {
  if (!page.own || !page.loggers?.length) return null;
  const recorded = (date: string) => page.temperature.filter(p => p.date === date && p.water_temp_c != null).map(p => p.water_temp_c).join(", ");
  return <section className="ch-panel"><h2>{say(locale, "Your temperature loggers here", "この地点の自分の水温ロガー")}</h2>
    <p className="ch-caption">{say(locale, "Temperatures of the days on which you took samples, from your own loggers with the same site name or within 1 km. Days are counted in UTC here.", "採水した日の水温です。地点名が同じか、1 km以内にある自分のロガーの記録を使用しています。ここでは日付をUTCで数えます。")}</p>
    {page.loggers.map((one, i) => { const name = [one.site, one.logger, one.depths.length ? `${[...new Set(one.depths)].join("–")} m` : ""].filter(Boolean).join(" · "), km = one.km == null ? "" : one.km < 0.1 ? say(locale, "less than 0.1 km", "0.1 km未満") : `${one.km.toFixed(1)} km`;
      const why = one.by === "distance" ? say(locale, `${km} from this site`, `この地点から${km}`) : say(locale, `same site name${km ? `, ${km} away` : "; distance not known"}`, `地点名が同じ${km ? `・距離${km}` : "・距離は不明"}`);
      return <div key={i} className="ep-logger"><h3>{name}</h3><p className="ch-caption">{link(openElsewhere, datasetUrl(one.dataset), one.dataset_name)} · {why}</p>
        {one.days.length ? <Wide label={name}><table className="ep-table"><thead><tr><th scope="col">{say(locale, "Sampling day", "採水日")}</th><th scope="col" className="num">{say(locale, "Daily mean (°C)", "日平均（°C）")}</th><th scope="col" className="num">{say(locale, "Lowest and highest (°C)", "最低・最高（°C）")}</th><th scope="col" className="num">{say(locale, "Readings", "記録数")}</th><th scope="col" className="num">{say(locale, "Recorded with the sample (°C)", "試料とともに記録（°C）")}</th></tr></thead>
          <tbody>{one.days.map(d => <tr key={d.date}><th scope="row">{formatDay(d.date, locale)}</th><td className="num">{d.mean.toFixed(1)}</td><td className="num">{d.min.toFixed(1)} – {d.max.toFixed(1)}</td><td className="num">{number(d.readings, locale)}</td><td className="num">{recorded(d.date) || "—"}</td></tr>)}</tbody></table></Wide>
          : <p className="ch-caption">{say(locale, "It has no readings on your sampling days.", "採水日の記録はありません。")}</p>}</div>; })}
    {!!page.loggers_not_shown && <p className="ep-more">{say(locale, "More of your loggers or logger datasets match this site than are shown here.", "この地点に当てはまるロガーやデータセットは、ほかにもあります。")}</p>}
  </section>;
}
