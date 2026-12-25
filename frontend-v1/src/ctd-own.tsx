"use client";
/** A person's own CTD stations on OCEAN's station pages: off until they switch it on, always labelled, never added into OCEAN's numbers. */
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { ProfileChart, SurfaceChart } from "./ctd-charts";
import { counterpart, measureLabel, measureName, rangeOf, stationUrl, type CtdCast, type CtdMeasure, type CtdStationPage, type OwnStationRow, type SurfacePoint } from "./ctd-model";
import { formatDay, mySiteId, number, parseMySite, say } from "./edna-model";
import { useShown, type Own } from "./edna-own";
import { link, Status, useLoad, type Go } from "./edna-pages";
import type { Locale } from "./model";
import { datasetUrl, jump, type Failure, type MyDataClient, type Result } from "./my-data";

export type OwnStations = Pick<Own, "available" | "shown" | "failure" | "set"> & { stations: OwnStationRow[] };

/** The person's stations and whether they are shown. The switch is the one of the eDNA pages. */
export function useOwnStations(mine?: MyDataClient): OwnStations {
  const [on, set] = useShown(), [stations, setStations] = useState<OwnStationRow[]>([]), [failure, setFailure] = useState<Failure | null>(null);
  useEffect(() => {
    setStations([]); setFailure(null);
    if (!mine) return;
    let current = true;
    void mine.stations().then((result) => { if (!current) return; if (result.ok) setStations(result.value); else setFailure(result.reason); });
    return () => { current = false; };
  }, [mine]);
  return { available: stations.length > 0, shown: on && stations.length > 0, failure: on ? failure : null, stations, set };
}

function opened<T>(result: Result<T> | undefined): T {
  if (result?.ok) return result.value;
  throw Object.assign(new Error("station unavailable"), { status_code: !result || result.reason === "missing" ? 404 : 503 });
}
export async function openOwnStation(mine: MyDataClient | undefined, id: string): Promise<CtdStationPage> {
  const own = parseMySite(id)!;
  return opened(await mine?.station(own.dataset, own.key));
}
export async function openOwnCast(mine: MyDataClient | undefined, id: string, cast: string): Promise<CtdCast> {
  const own = parseMySite(id)!;
  return opened(await mine?.stationCast(own.dataset, own.key, cast));
}
export const ownMissing = (locale: Locale) => say(locale, "This station isn't available. Its dataset may be turned off or deleted, or its files replaced.", "この観測点は利用できません。データセットがオフになっているか、削除またはファイルの差し替えが行われた可能性があります。");

export function OwnStationList({ rows, locale, go }: { rows: OwnStationRow[]; locale: Locale; go: Go }) {
  return <section className="ch-panel ep-own" aria-labelledby="ctd-own-stations"><h2 id="ctd-own-stations">{say(locale, "My stations", "自分の観測点")}</h2>
    <p className="ep-more">{say(locale, "Only you can see these. They aren't in OCEAN's totals.", "あなただけが見られます。OCEANの合計には含まれません。")}</p>
    <div className="ep-table-wrap"><table className="ep-table"><thead><tr><th scope="col">{say(locale, "Station", "観測点")}</th><th scope="col" className="num">{say(locale, "Casts", "キャスト")}</th><th scope="col">{say(locale, "Dataset", "データセット")}</th></tr></thead>
      <tbody>{rows.map((s) => <tr key={`${s.dataset}:${s.key}`}><td>{link(go, stationUrl(mySiteId(s.dataset, s.key)), s.station)}</td><td className="num">{number(s.casts, locale)}</td><td>{link(jump, datasetUrl(s.dataset), s.dataset_name)}</td></tr>)}</tbody></table></div></section>;
}

/** Where the numbers come from, and what was left out of them. */
export function OwnStationSource({ own, locale }: { own: NonNullable<CtdStationPage["own"]>; locale: Locale }) {
  return <div className="ep-note"><p>{say(locale, "From your dataset ", "データセット：")}{link(jump, datasetUrl(own.dataset), own.name)}{say(locale, ". Only you can see it, and OCEAN hasn't reviewed it.", "。あなただけが見られます。OCEANの確認は受けていません。")}</p>
    {own.collectedBy && <p>{say(locale, "Collected by: ", "採集者：")}{own.collectedBy}</p>}
    <p>{say(locale, "Method: ", "方法：")}{own.method || say(locale, "not recorded", "記録なし")}</p>
    <p>{say(locale, "Values are as in your file. Marks for missing data and values the sea can't have are left out.", "値はファイルのままです。欠測を示す値と、海ではありえない値は除いています。")}</p></div>;
}

/** Why two measurements do not share a scale. */
function apartText(why: "unstated" | "different" | "ph", ocean: CtdMeasure, mine: CtdMeasure, locale: Locale): string {
  if (why === "ph") return say(locale, "pH has no unit, and is measured on more than one scale. The files don't say which, so each chart has its own axis: don't compare the values.", "pHには単位がなく、測定に使う尺度が複数あります。どの尺度かファイルに記載がないため、軸は別々です。値は比較しないでください。");
  if (why === "different") return say(locale, `The units differ (OCEAN: ${ocean.unit}, yours: ${mine.unit}), so each chart has its own axis: don't compare the values.`, `単位が異なるため（OCEAN：${ocean.unit}、自分：${mine.unit}）、軸は別々です。値は比較しないでください。`);
  return ocean.unit === null ? say(locale, "OCEAN's files don't state the unit of this measurement, so each chart has its own axis: don't compare the values.", "OCEANのファイルにこの項目の単位の記載がないため、軸は別々です。値は比較しないでください。")
    : say(locale, "Your file doesn't state the unit of this measurement, so each chart has its own axis: don't compare the values.", "自分のファイルにこの項目の単位の記載がないため、軸は別々です。値は比較しないでください。");
}

const days = (...lists: SurfacePoint[][]) => rangeOf(...lists.map((list) => list.map((p) => Date.parse(p.date))));
export const castLabel = (cast: { date: string; label?: string }, locale: Locale) => cast.label ? `${formatDay(cast.date, locale)} · ${cast.label}` : formatDay(cast.date, locale);

type BesideProps = { page: CtdStationPage; title: string; shown: CtdMeasure; cast: ReturnType<typeof useLoad<CtdCast>>; own: OwnStations; mine?: MyDataClient; locale: Locale; go: Go;
  beside: string | null; besideCast: string | null; pick: (change: { measure?: string; beside?: string | null; besideCast?: string | null }) => void };

/** One of the person's stations next to OCEAN's: two charts for each view, never one line. */
export function Beside({ page, title, shown, cast, own, mine, locale, go, beside, besideCast, pick }: BesideProps) {
  const known = own.stations.some((s) => mySiteId(s.dataset, s.key) === beside);
  const datasets = useMemo(() => [...new Map(own.stations.map((s) => [s.dataset, s.dataset_name]))], [own.stations]);
  return <section className="ch-panel ep-own ctd-beside" aria-labelledby="ctd-beside"><h2 id="ctd-beside">{say(locale, "Beside one of my stations", "自分の観測点と並べて表示")}</h2>
    <p className="ep-more">{say(locale, "OCEAN's files give no station positions, so nothing here says how far apart the two are. The two are never added together. Instruments and days differ too, so a difference isn't always a difference in the water.",
      "OCEANのファイルには観測点の位置がないため、2つの観測点の距離はわかりません。両者の値を合算することはありません。測定器や観測日も異なるため、差が必ずしも海水の違いを示すとは限りません。")}</p>
    <div className="ctd-controls"><label>{say(locale, "My station", "自分の観測点")}<select value={beside ?? ""} onChange={(e) => pick({ beside: e.target.value || null, besideCast: null })}>
      <option value="">{say(locale, "None", "なし")}</option>
      {beside && !known && <option value={beside}>{say(locale, "Not available", "利用できません")}</option>}
      {datasets.map(([id, name]) => <optgroup key={id} label={name}>{own.stations.filter((s) => s.dataset === id).map((s) => <option key={s.key} value={mySiteId(s.dataset, s.key)}>{s.station}</option>)}</optgroup>)}</select></label>
      {beside && <label>{say(locale, "Measurement", "測定項目")}<select value={shown.id} onChange={(e) => pick({ measure: e.target.value })}>{page.measures.map((m) => <option key={m.id} value={m.id}>{measureLabel(m, locale)}</option>)}</select></label>}</div>
    {beside && <Pair key={beside} {...{ page, title, shown, cast, mine, locale, go, beside, besideCast, pick }} />}
  </section>;
}

function Side({ mine, name, children, locale }: { mine?: boolean; name: string; children: ReactNode; locale: Locale }) {
  return <div className={mine ? "ctd-side ctd-mine" : "ctd-side"}><h4><span className="ctd-key" aria-hidden="true" />{mine ? say(locale, "My data: ", "マイデータ：") : "OCEAN: "}{name}</h4>{children}</div>;
}

function Pair({ page, title, shown, cast, mine, locale, go, beside, besideCast, pick }: Omit<BesideProps, "own" | "beside"> & { beside: string }) {
  const state = useLoad<CtdStationPage>(() => openOwnStation(mine, beside), `ctd-station:${beside}`);
  const castId = besideCast ?? (state.status === "ready" ? state.value.cast_list[state.value.cast_list.length - 1].id : null);
  // Until the station has said which cast is its latest, there is nothing to ask for.
  const ownCast = useLoad<CtdCast>(() => castId ? openOwnCast(mine, beside, castId) : new Promise(() => undefined), `ctd-cast:${beside}:${castId}`);
  if (state.status !== "ready") return <Status state={state} locale={locale} missing={ownMissing(locale)} />;
  const own = state.value, match = counterpart(shown, own.measures), source = own.own && <OwnStationSource own={own.own} locale={locale} />;
  if (!match) return <><p className="ep-note" role="status">{say(locale, `Your station ${own.station} has no values for ${measureName(shown.id, "en")}. It has: ${own.measures.map((m) => measureLabel(m, locale)).join(", ")}.`, `自分の観測点「${own.station}」には${measureName(shown.id, "ja")}の値がありません。測定項目：${own.measures.map((m) => measureLabel(m, locale)).join("、")}。`)}</p>{source}</>;
  const theirs = page.near_surface.series[shown.id], ours = own.near_surface.series[match.measure.id];
  const surface = match.comparable ? rangeOf(theirs.map((p) => p.median), ours.map((p) => p.median)) : null, time = days(theirs, ours);
  const oceanValues = cast.status === "ready" ? cast.value.measures.find((m) => m.id === shown.id) : undefined;
  const ownValues = ownCast.status === "ready" ? ownCast.value.measures.find((m) => m.id === match.measure.id) : undefined;
  const profile = match.comparable ? rangeOf(oceanValues?.values ?? [], ownValues?.values ?? []) : null;
  const deepest = rangeOf([0], cast.status === "ready" ? cast.value.depth : [], ownCast.status === "ready" ? ownCast.value.depth : [])!.high || 1;
  const none = <p className="ep-note">{say(locale, "This cast has no values for this measurement.", "このキャストにはこの項目の値がありません。")}</p>;
  return <>
    <p className="ep-note" role="status">{match.why ? apartText(match.why, shown, match.measure, locale)
      : say(locale, `Both are in ${shown.unit}, so the two charts of each pair use the same axis.`, `どちらも単位が${shown.unit}のため、左右のグラフは同じ軸で表示しています。`)}</p>
    <h3>{say(locale, "Near the surface over time", "表層付近の時間変化")}</h3>
    <div className="ctd-pair">
      <Side name={title} locale={locale}><SurfaceChart points={theirs} measure={shown} depth={page.near_surface.depth_m} scale={surface} time={time} locale={locale} /></Side>
      <Side mine name={own.station} locale={locale}><SurfaceChart points={ours} measure={match.measure} depth={own.near_surface.depth_m} scale={surface} time={time} locale={locale} /></Side></div>
    <h3>{say(locale, "Depth profile of one cast", "1キャストの深度プロファイル")}</h3>
    <div className="ctd-controls"><label>{say(locale, "My cast", "自分のキャスト")}<select value={castId ?? ""} onChange={(e) => pick({ besideCast: e.target.value })}>
      {!own.cast_list.some((c) => c.id === castId) && <option value={castId ?? ""}>{say(locale, "Choose a cast", "キャストを選択")}</option>}
      {[...own.cast_list].reverse().map((c) => <option key={c.id} value={c.id}>{castLabel(c, locale)}</option>)}</select></label></div>
    <div className="ctd-pair">
      <Side name={cast.status === "ready" ? `${title}, ${formatDay(cast.value.date, locale)}` : title} locale={locale}>{cast.status !== "ready" ? <Status state={cast} locale={locale} missing={say(locale, "Choose one of OCEAN's casts above.", "上でOCEANのキャストを選んでください。")} />
        : oceanValues ? <ProfileChart cast={cast.value} measure={oceanValues} deepest={deepest} scale={profile} locale={locale} /> : none}</Side>
      <Side mine name={ownCast.status === "ready" ? `${own.station}, ${formatDay(ownCast.value.date, locale)}` : own.station} locale={locale}>{ownCast.status !== "ready" ? <Status state={ownCast} locale={locale} missing={say(locale, "This cast is not at this station. Choose another one.", "このキャストはこの観測点にありません。別のキャストを選んでください。")} />
        : ownValues ? <ProfileChart cast={ownCast.value} measure={ownValues} deepest={deepest} scale={profile} locale={locale} /> : none}</Side></div>
    <p className="ep-more">{link(go, stationUrl(beside), say(locale, `Open the page of ${own.station}`, `「${own.station}」のページを開く`), "text-button")}</p>
    {source}
  </>;
}
