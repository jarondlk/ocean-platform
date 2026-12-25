"use client";
/** CTD stations in the Context Catalog: a list by area and one page per station. Computed from the data, no model involved. */
import { useMemo, useRef } from "react";
import { ChevronLeft, ChevronRight, Waves } from "lucide-react";
import type { CatalogueClient } from "./catalogue-service";
import { ProfileChart, SurfaceChart } from "./ctd-charts";
import { Beside, castLabel, openOwnCast, openOwnStation, OwnStationList, OwnStationSource, ownMissing, useOwnStations, type OwnStations } from "./ctd-own";
import { areaName, depthRange, measureLabel, measureName, neighbours, reading, stationsUrl, stationUrl, type CtdCast, type CtdStationPage, type CtdStationRow } from "./ctd-model";
import { formatDay, number, parseMySite, say, span } from "./edna-model";
import { OwnSwitch } from "./edna-own";
import { Back, Limits, link, Status, useLoad, type Go } from "./edna-pages";
import type { Locale } from "./model";
import type { MyDataClient } from "./my-data";
import { ProvenanceCard } from "./provenance-card";
import "./catalogue-home.css";
import "./edna.css";
import "./ctd.css";

/** Entry card on the catalogue overview, and on the catalogue's own CTD dataset, whose file is a separate copy. */
export function CtdEntry({ locale, go, separate = false }: { locale: Locale; go: Go; separate?: boolean }) {
  return <nav className="ep-entry" aria-label={say(locale, "CTD stations", "CTD観測点")}>
    {link(go, stationsUrl(), <><strong><Waves size={15} aria-hidden="true" />{say(locale, "CTD stations", "CTD観測点")}</strong>
      <span>{say(locale, "Depth profiles and changes near the surface at each station in Ishinomaki, Mutsu and Onagawa.", "石巻・むつ・女川の各観測点の深度プロファイルと、表層付近の変化。")}
        {separate && say(locale, " These pages use the data assistant's CTD files. Their Onagawa file differs from this dataset, and the two have not been compared.", "このページはデータアシスタントのCTDファイルを使っています。女川のファイルはこのデータセットとは異なり、比較は行っていません。")}</span></>)}
  </nav>;
}

function PositionNote({ locale }: { locale: Locale }) {
  return <p className="ep-note">{say(locale, "The positions of these stations are not recorded in the data, so there is no map.", "観測点の位置はデータに記録されていないため、地図はありません。")}</p>;
}

function Source({ client, page, locale }: { client: CatalogueClient; page: { limits: string[]; sources: { name: string; url: string | null; id?: string }[] }; locale: Locale }) {
  return <><section className="ch-panel"><h2>{say(locale, "Where it came from", "出典")}</h2>
    {page.sources.map((s) => s.id && <ProvenanceCard key={s.id} client={client} entryId={s.id} locale={locale} />)}</section>
    <Limits page={page} locale={locale} /></>;
}

export function CtdStations({ client, mine, locale, go }: { client: CatalogueClient; mine?: MyDataClient; locale: Locale; go: Go }) {
  const state = useLoad(client.ctdStations && ((s) => client.ctdStations!(s)), "ctd-stations"), own = useOwnStations(mine);
  const areas = useMemo(() => {
    const groups = new Map<string, CtdStationRow[]>();
    if (state.status === "ready") for (const s of state.value.stations) groups.set(s.area, [...groups.get(s.area) ?? [], s]);
    return [...groups];
  }, [state]);
  const title = say(locale, "CTD stations", "CTD観測点");
  return <section className="catalogue-home ep-page" aria-label={title}>
    <Back go={go} url="/?view=catalogue" label={say(locale, "Context Catalog", "コンテキストカタログ")} />
    <header className="cd-heading"><h1>{title}</h1>
      <p>{say(locale, "Places where an instrument was lowered through the water to measure it at each depth. One lowering is called a cast.", "測定器を水中に下ろし、深度ごとに水質を測った場所です。1回の観測を「キャスト」と呼びます。")}</p></header>
    {state.status !== "ready" ? <Status state={state} locale={locale} missing="" /> : <>
      <p className="ep-more">{say(locale, `${number(state.value.coverage.casts, locale)} casts at ${state.value.coverage.stations} stations in ${state.value.coverage.areas} areas, ${span(state.value.coverage.first, state.value.coverage.last, locale)}.`,
        `${span(state.value.coverage.first, state.value.coverage.last, locale)}、${state.value.coverage.areas} 地域 ${state.value.coverage.stations} 観測点の ${number(state.value.coverage.casts, locale)} キャスト。`)}</p>
      <PositionNote locale={locale} />
      <OwnSwitch own={own} locale={locale} label={say(locale, "Also show my stations", "自分の観測点も表示")} />
      {own.shown && <OwnStationList rows={own.stations} locale={locale} go={go} />}
      {own.shown && <h2 className="ep-group">{say(locale, "OCEAN's stations", "OCEANの観測点")}</h2>}
      {areas.map(([area, rows]) => <section key={area} className="ch-panel"><h2>{areaName(area, locale)}</h2>
        <div className="ep-table-wrap"><table className="ep-table"><caption className="sr-only">{say(locale, `CTD stations in ${area}`, `${areaName(area, locale)}のCTD観測点`)}</caption>
          <thead><tr><th scope="col">{say(locale, "Station", "観測点")}</th><th scope="col" className="num">{say(locale, "Casts", "キャスト")}</th><th scope="col">{say(locale, "First and last cast", "最初と最後のキャスト")}</th><th scope="col" className="num">{say(locale, "Depths", "深度")}</th><th scope="col">{say(locale, "Measured", "測定項目")}</th></tr></thead>
          <tbody>{rows.map((s) => <tr key={s.id}><td>{link(go, stationUrl(s.id), s.station)}</td><td className="num">{number(s.casts, locale)}</td><td>{span(s.first, s.last, locale)}</td><td className="num">{depthRange(s.depth_min, s.depth_max, locale)}</td><td><Measured row={s} locale={locale} /></td></tr>)}</tbody></table></div></section>)}
      <Source client={client} page={state.value} locale={locale} />
    </>}
  </section>;
}

/** What was measured; a measurement missing from some casts says how many have it. */
function Measured({ row, locale }: { row: CtdStationRow; locale: Locale }) {
  return <span className="ctd-measures">{row.measures.map((m) => m.casts === row.casts ? measureName(m.id, locale)
    : say(locale, `${measureName(m.id, locale)} (${m.casts} of ${row.casts} casts)`, `${measureName(m.id, locale)}（${row.casts} キャスト中 ${m.casts}）`)).join(say(locale, ", ", "、"))}</span>;
}

type StationProps = { client: CatalogueClient; mine?: MyDataClient; locale: Locale; go: Go; /** Opens an address without moving the page. */ stay: Go; id: string; cast: string | null; measure: string | null; /** One of the person's stations to show beside this one, and its cast. */ beside: string | null; besideCast: string | null };

export function CtdStation({ client, mine, locale, go, stay, id, cast, measure, beside, besideCast }: StationProps) {
  const isOwn = parseMySite(id) !== null, own = useOwnStations(isOwn ? undefined : mine);
  const state = useLoad<CtdStationPage>(isOwn ? () => openOwnStation(mine, id) : client.ctdStation && ((s) => client.ctdStation!(id, s)), `ctd-station:${id}`);
  // An own station's address is a key, not a name to show.
  const title = state.status === "ready" ? `${areaName(state.value.area, locale)} ${state.value.station}`.trim() : isOwn ? say(locale, "Your station", "自分の観測点") : id.replace(":", " ");
  return <section className={`catalogue-home ep-page${isOwn ? " ctd-own-page" : ""}`} aria-label={title}>
    <Back go={go} url={stationsUrl()} label={say(locale, "All CTD stations", "すべてのCTD観測点")} />
    {state.status !== "ready" ? <><header className="cd-heading"><h1>{title}</h1></header><Status state={state} locale={locale} missing={isOwn ? ownMissing(locale) : say(locale, "This station is not in the CTD data.", "この観測点はCTDデータにありません。")} /></>
      : <StationView page={state.value} title={title} {...{ client, mine, own, locale, go, stay, cast, measure, beside, besideCast }} />}
  </section>;
}

function StationView({ page, title, client, mine, own, locale, go, stay, cast, measure, beside, besideCast }: Omit<StationProps, "id"> & { page: CtdStationPage; title: string; own: OwnStations }) {
  const profiles = useRef<HTMLElement>(null);
  const shown = page.measures.find((m) => m.id === measure) ?? page.measures[0];
  const castId = cast ?? page.cast_list[page.cast_list.length - 1].id;
  const { previous, next } = neighbours(page.cast_list, castId);
  const castState = useLoad<CtdCast>(page.own ? () => openOwnCast(mine, page.id, castId) : client.ctdCast && ((s) => client.ctdCast!(page.id, castId, s)), `ctd-cast:${page.id}:${castId}`);
  const to = (change: { cast?: string; measure?: string; beside?: string | null; besideCast?: string | null }) => {
    const next = { cast, measure, beside, besideCast, ...change };
    return stationUrl(page.id, next.cast, next.measure, next.beside, next.besideCast);
  };
  const pick = (value: string) => stay(to({ cast: value }));
  return <>
    <header className="cd-heading"><span className="ch-tag ch-ctd"><span className="ch-dot ch-ctd" aria-hidden="true" />{page.own ? say(locale, "My data", "マイデータ") : say(locale, "CTD station", "CTD観測点")}</span><h1>{title}</h1></header>
    <dl className="cd-facts">
      <div><dt>{say(locale, "Casts", "キャスト")}</dt><dd>{number(page.casts, locale)}</dd></div>
      <div><dt>{say(locale, "First and last cast", "最初と最後のキャスト")}</dt><dd>{span(page.first, page.last, locale)}</dd></div>
      <div><dt>{say(locale, "Depths", "深度")}</dt><dd>{depthRange(page.depth_min, page.depth_max, locale)}</dd></div>
      <div><dt>{say(locale, "Position", "位置")}</dt><dd>{page.lat != null && page.lon != null ? `${page.lat}, ${page.lon}` : say(locale, "Not recorded", "記録なし")}</dd></div>
    </dl>
    <div className="ctd-note"><strong>{say(locale, "Measured: ", "測定項目：")}</strong><Measured row={page} locale={locale} /></div>
    {page.own ? <OwnStationSource own={page.own} locale={locale} /> : <p className="ep-note">{say(locale, "Values are shown as recorded and have not been quality-checked. Some readings, mostly at the surface and near the bottom, may be instrument errors. The code 99999 is treated as no reading.",
      "値は記録のまま表示し、品質確認はしていません。特に海面や海底付近の値には、測定器の誤差が含まれる場合があります。99999 は測定値なしとして扱います。")}</p>}
    {shown && <section className="ch-panel"><h2>{say(locale, "Near the surface over time", "表層付近の時間変化")}</h2>
      <div className="ctd-controls"><label>{say(locale, "Measurement", "測定項目")}<select value={shown.id} onChange={(e) => stay(to({ measure: e.target.value }))}>
        {page.measures.map((m) => <option key={m.id} value={m.id}>{measureLabel(m, locale)}</option>)}</select></label></div>
      <SurfaceChart key={shown.id} points={page.near_surface.series[shown.id]} measure={shown} depth={page.near_surface.depth_m} locale={locale} /></section>}
    <section className="ch-panel" ref={profiles}><h2>{say(locale, "Depth profiles of one cast", "1キャストの深度プロファイル")}</h2>
      <div className="ctd-controls"><label>{say(locale, "Cast", "キャスト")}<select value={castId} onChange={(e) => pick(e.target.value)}>
        {!page.cast_list.some((c) => c.id === castId) && <option value={castId}>{say(locale, "Choose a cast", "キャストを選択")}</option>}
        {[...page.cast_list].reverse().map((c) => <option key={c.id} value={c.id}>{castLabel(c, locale)}</option>)}</select></label>
        <button className="button secondary" disabled={!previous} onClick={() => previous && pick(previous)}><ChevronLeft size={15} aria-hidden="true" />{say(locale, "Earlier", "前へ")}</button>
        <button className="button secondary" disabled={!next} onClick={() => next && pick(next)}>{say(locale, "Later", "次へ")}<ChevronRight size={15} aria-hidden="true" /></button></div>
      <CastView state={castState} locale={locale} /></section>
    {!page.own && shown && <OwnSwitch own={own} locale={locale} label={say(locale, "Also show one of my stations", "自分の観測点も表示")} />}
    {!page.own && shown && own.shown && <Beside page={page} title={title} shown={shown} cast={castState} own={own} mine={mine} locale={locale} go={go} beside={beside} besideCast={besideCast} pick={(change) => stay(to(change))} />}
    <section className="ch-panel"><h2>{say(locale, "All casts", "すべてのキャスト")}</h2>
      {page.cast_list.length < page.casts && <p className="ep-more">{say(locale, `Only the latest ${number(page.cast_list.length, locale)} casts are on this page.`, `このページに表示しているのは、新しい順に${number(page.cast_list.length, locale)}キャストのみです。`)}</p>}
      <div className="ep-table-wrap"><table className="ep-table"><thead><tr><th scope="col">{say(locale, "Date", "日付")}</th><th scope="col">{say(locale, "Cast label", "キャストのラベル")}</th><th scope="col" className="num">{say(locale, "Deepest reading", "最も深い測定")}</th><th scope="col" className="num">{say(locale, "Depth readings", "深度ごとの測定数")}</th></tr></thead>
        <tbody>{[...page.cast_list].reverse().map((c) => <tr key={c.id} aria-current={c.id === castId ? "true" : undefined}><td>{link((url) => { stay(url); profiles.current?.scrollIntoView(); }, to({ cast: c.id }), formatDay(c.date, locale))}</td><td>{c.label ?? c.id}</td><td className="num">{reading(c.depth_max, locale)} m</td><td className="num">{number(c.readings, locale)}</td></tr>)}</tbody></table></div></section>
    {!page.own && <Source client={client} page={page} locale={locale} />}
  </>;
}

function CastView({ state, locale }: { state: ReturnType<typeof useLoad<CtdCast>>; locale: Locale }) {
  if (state.status !== "ready") return <div className="ctd-cast ctd-loading"><Status state={state} locale={locale} missing={say(locale, "This cast is not at this station. Choose another one.", "このキャストはこの観測点にありません。別のキャストを選んでください。")} /></div>;
  const cast = state.value, deepest = cast.depth.reduce<number>((a, d) => Math.max(a, d ?? 0), 0);
  return <div className="ctd-cast">
    <p className="ctd-note">{say(locale, `${formatDay(cast.date, locale)}, ${number(cast.readings, locale)} depth readings. The surface is at the top, and each chart has its own scale.`, `${formatDay(cast.date, locale)}、深度ごとの測定 ${number(cast.readings, locale)} 件。上が海面です。目盛りは項目ごとに異なります。`)}
      {!cast.one_way && say(locale, " In this cast the instrument went down and came back up, so a depth can have more than one value.", "このキャストは下降と上昇の両方を含むため、同じ深度に複数の値があります。")}
      {(cast.every ?? 1) > 1 && say(locale, ` One reading in ${cast.every} is shown.`, `測定値は${cast.every}件に1件を表示しています。`)}</p>
    <div className="ctd-profiles">{cast.measures.map((m) => <ProfileChart key={m.id} cast={cast} measure={m} deepest={deepest} locale={locale} />)}</div>
  </div>;
}
