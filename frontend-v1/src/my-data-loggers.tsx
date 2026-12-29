"use client";
/** A person's own temperature loggers: naming the site of a file, and one logger at a time drawn by day. */
import { useCallback, useEffect, useRef, useState, type PointerEvent } from "react";
import type { Locale } from "./model";
import { axisEnds } from "./edna-model";
import { off, useWidth } from "./page-hooks";
import { ticks } from "./my-data-casts";
import { dateOrder, failureText, say, type ColumnChoices, type Daily, type Failure, type Logger, type Loggers, type MyDataClient, type Report } from "./my-data";

const count = (value: number) => value.toLocaleString("en");
/** A time between readings, in the largest unit that keeps it whole. */
export function every(seconds: number, locale: Locale): string {
  const [size, en, ja] = ([[86400, "day", "日"], [3600, "h", "時間"], [60, "min", "分"], [1, "s", "秒"]] as const).find(([size]) => seconds >= size && seconds % size === 0) ?? [1, "s", "秒"] as const;
  const value = seconds / size;
  return say(locale, `${value} ${en}${en === "day" && value !== 1 ? "s" : ""}`, `${value}${ja}`);
}
export const depthText = (depths: readonly number[]) => depths.length ? `${[...new Set(depths)].join("–")} m` : "";
/** A logger by its name or, where it has none, its depth. */
const loggerName = (one: Logger) => [one.logger, depthText(one.depths)].filter(Boolean).join(" · ");
const fullName = (one: Logger) => [one.site, loggerName(one)].filter(Boolean).join(" · ");

/** For a file without a column for the site: the person says it once for the whole file. */
export function SiteName({ report, locale, busy, onColumns }: { report: Report; locale: Locale; busy: boolean; onColumns: (columns: ColumnChoices) => void }) {
  const columns = report.columns?.temperatures, read = columns?.read.site, now = read?.startsWith("=") ? read.slice(1) : "";
  const [name, setName] = useState(now);
  useEffect(() => setName(now), [now]);
  if (!columns || read !== undefined && !now) return null;
  const clean = name.trim().replace(/\s+/g, " "), idle = busy || !clean || clean === now;
  return <form className="md-site-name" onSubmit={(event) => { event.preventDefault(); if (!idle) onColumns({ temperatures: { site: "=" + clean } }); }}>
    <label className="md-field"><span>{say(locale, "Site name for the whole file", "ファイル全体の地点名")}</span>
      <input value={name} maxLength={120} onChange={(event) => setName(event.target.value)} aria-invalid={!now || undefined} /></label>
    <button type="submit" className="button secondary" {...off(idle)}>{say(locale, "Use this name", "この名前を使う")}</button>
    <p className="md-muted">{say(locale, "Write it as in your eDNA data, so that the two are shown together.", "環境DNAのデータと同じ表記にすると、両方を合わせて表示できます。")}</p></form>;
}

/** For dates such as 06/01/24 whose order the file doesn't settle. */
export function DateOrder({ report, locale, busy, onColumns }: { report: Report; locale: Locale; busy: boolean; onColumns: (columns: ColumnChoices) => void }) {
  const orders = report.columns?.temperatures?.orders;
  if (!orders) return null;
  const read = orders.options.includes(orders.read ?? "") ? orders.read! : "";
  return <label className="md-field"><span>{say(locale, "Order of the dates in the file", "ファイルの日付の順序")}</span>
    <select className={read ? undefined : "is-open"} aria-invalid={!read || undefined} value={read} {...off(busy)} onChange={(event) => { if (event.target.value) onColumns({ temperatures: { date_order: "=" + event.target.value } }); }}>
      {!read && <option value="">{say(locale, "Choose an order", "順序を選択")}</option>}{orders.options.map(order => <option key={order} value={order}>{dateOrder(order, locale)}</option>)}</select></label>;
}

const DAY = 86400e3, H = 240, L = 34, R = 10, T = 10, B = 22;
/** The daily mean as a line and the daily range as a band. Days without readings are gaps. `step`: the usual days between two readings; `full`: the readings of a whole day. A day with fewer than half of them has an open dot. */
export function DailyChart({ daily, name, step = 1, full = 1, locale }: { daily: Daily; name: string; step?: number; full?: number; locale: Locale }) {
  const [W, ref] = useWidth(280, 860, 360), [at, setAt] = useState<number | null>(null);
  const times = daily.date.map(d => Date.parse(d)), t0 = times[0], t1 = times.at(-1)!, span = Math.max(DAY, t1 - t0);
  const low = Math.min(...daily.min), high = Math.max(...daily.max), down = ticks(low, high, 5);
  const x = (t: number) => t0 === t1 ? (L + W - R) / 2 : L + (t - t0) / span * (W - L - R), y = (v: number) => T + (1 - (v - down[0]) / (down.at(-1)! - down[0])) * (H - T - B);
  const runs: number[][] = [];
  times.forEach((t, i) => { if (i && t - times[i - 1] <= step * DAY) runs.at(-1)!.push(i); else runs.push([i]); });
  const line = (at: number[], values: number[]) => at.map(i => `${x(times[i]).toFixed(1)},${y(values[i]).toFixed(1)}`);
  const point = (event: PointerEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect(), t = t0 + ((event.clientX - box.left) / box.width * W - L) / (W - L - R) * span;
    let near = 0; times.forEach((other, i) => { if (Math.abs(other - t) < Math.abs(times[near] - t)) near = i; });
    setAt(near);
  };
  const ends = axisEnds(t0, t1, locale), few = times.length <= 60, part = (i: number) => daily.readings[i] * 2 < full;
  return <figure className="md-profile md-daily" ref={ref}><figcaption><span className="md-daily-keys"><i className="md-key-mean" aria-hidden="true" />{say(locale, "Daily mean", "日平均")}<i className="md-key-range" aria-hidden="true" />{say(locale, "Lowest to highest of the day", "日最低～日最高")}</span>
    <span aria-hidden="true">{at === null ? "\u00a0" : `${daily.date[at]} · ${daily.mean[at].toFixed(1)} °C (${daily.min[at].toFixed(1)} – ${daily.max[at].toFixed(1)})`}</span></figcaption>
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={say(locale, `Daily water temperature at ${name}, ${daily.date[0]} to ${daily.date.at(-1)}: ${low.toFixed(1)} to ${high.toFixed(1)} °C`, `${name}の日ごとの水温、${daily.date[0]}～${daily.date.at(-1)}：${low.toFixed(1)}～${high.toFixed(1)} °C`)}
      onPointerMove={point} onPointerDown={point} onPointerLeave={() => setAt(null)}>
      {down.map(v => <g key={v}><line className="md-grid" x1={L} x2={W - R} y1={y(v)} y2={y(v)} /><text x={L - 6} y={y(v) + 4} textAnchor="end">{v}°</text></g>)}
      {ends.map((end, i) => <text key={i} x={i ? W - R : ends.length > 1 ? L : (L + W - R) / 2} y={H - 5} textAnchor={i ? "end" : ends.length > 1 ? "start" : "middle"}>{end}</text>)}
      {runs.map(run => run.length > 1 ? <polygon key={run[0]} className="md-range" points={[...line(run, daily.max), ...line(run, daily.min).reverse()].join(" ")} />
        : <line key={run[0]} className="md-range-one" x1={x(times[run[0]])} x2={x(times[run[0]])} y1={y(daily.max[run[0]])} y2={y(daily.min[run[0]])} />)}
      {runs.filter(run => run.length > 1).map(run => <polyline key={run[0]} points={line(run, daily.mean).join(" ")} />)}
      {times.map((t, i) => few || part(i) || runs.some(run => run.length === 1 && run[0] === i) ? <circle key={i} className={part(i) ? "is-part" : undefined} cx={x(t)} cy={y(daily.mean[i])} r={few || part(i) ? 2.5 : 1.5} /> : null)}
      {at !== null && <><line className="md-at" x1={x(times[at])} x2={x(times[at])} y1={T} y2={H - B} /><circle className="md-at-dot" cx={x(times[at])} cy={y(daily.mean[at])} r={4.5} /></>}
    </svg></figure>;
}

/** One logger: its days as a chart, and the same numbers as a table. */
export function LoggerView({ data, locale }: { data: Loggers; locale: Locale }) {
  const [open, setOpen] = useState(false), { chosen, daily } = data, title = say(locale, "Numbers of each day", "日ごとの数値");
  const full = chosen.interval ? 86400 / chosen.interval : 1, partial = daily.readings.filter(n => n * 2 < full).length;
  return <>
    <h3 className="md-cast-name" aria-live="polite">{fullName(chosen)}</h3>
    <p className="md-muted">{say(locale, `Days are counted in ${data.zone}. Values the sea can't have are left out.`, `日付は${data.zone}で数えます。海ではありえない値は除いています。`)}
      {data.days > daily.date.length && say(locale, ` The last ${count(daily.date.length)} of ${count(data.days)} days are shown.`, ` ${count(data.days)}日のうち、最後の${count(daily.date.length)}日を表示しています。`)}</p>
    {partial > 0 && <p className="md-muted">{say(locale, `${partial === 1 ? "1 day has" : `${count(partial)} days have`} fewer than half of the usual readings: open dots. Their mean may not stand for the whole day.`, `記録数が通常の半分未満の日が${count(partial)}日あります（白抜きの点）。その日の平均は、1日全体を表さない場合があります。`)}</p>}
    <DailyChart full={full} daily={daily} name={fullName(chosen)} step={Math.max(1, Math.ceil((chosen.interval ?? 0) / 86400 * 1.5))} locale={locale} />
    <details onToggle={(event) => setOpen(event.currentTarget.open)}><summary>{title}</summary>
      {open && <div className="md-table" tabIndex={0} role="region" aria-label={title}><table><thead><tr>{[say(locale, "Day", "日付"), say(locale, "Mean (°C)", "平均（°C）"), say(locale, "Lowest", "最低"), say(locale, "Highest", "最高"), say(locale, "Readings", "記録数")].map(head => <th key={head} scope="col">{head}</th>)}</tr></thead>
        <tbody>{daily.date.map((date, i) => <tr key={date}><th scope="row">{date}</th><td>{daily.mean[i].toFixed(2)}</td><td>{daily.min[i].toFixed(2)}</td><td>{daily.max[i].toFixed(2)}</td><td>{count(daily.readings[i])}</td></tr>)}</tbody></table></div>}</details>
  </>;
}

export function LoggerPanel({ id, locale, client, lost }: { id: string; locale: Locale; client: MyDataClient; lost: (reason: Failure) => void }) {
  const [data, setData] = useState<Loggers | null>(null), [busy, setBusy] = useState(false), [failure, setFailure] = useState<Failure | null>(null);
  const turn = useRef(0), seen = useRef(new Map<string, Loggers>()), asked = useRef<string | undefined>(undefined);
  const open = useCallback(async (key?: string) => {
    const mine = ++turn.current, known = key && seen.current.get(key);
    asked.current = key; setFailure(null);
    if (known) { setBusy(false); setData(known); return; }
    setBusy(true);
    const result = await client.logger(id, key);
    if (mine !== turn.current) return;
    setBusy(false);
    if (!result.ok) { lost(result.reason); setFailure(result.reason); return; }
    seen.current.set(result.value.chosen.key, result.value); setData(result.value);
  }, [client, id, lost]);
  useEffect(() => { void open(); return () => { turn.current += 1; }; }, [open]);
  const heading = <h2 id="md-loggers">{say(locale, "Water temperature", "水温")}</h2>;
  const failed = failure && <div className="md-notice is-error" role="alert"><p>{failureText(failure, locale)}</p><button type="button" className="button secondary" onClick={() => void open(asked.current)}>{say(locale, "Try again", "再試行")}</button></div>;
  if (!data) return <section className="md-panel" aria-labelledby="md-loggers">{heading}{failed || <p className="md-muted" role="status">{say(locale, "Loading…", "読み込み中…")}</p>}</section>;
  const list = data.loggers, label = say(locale, `Loggers (${list.length})`, `ロガー（${list.length}）`);
  return <section className="md-panel" aria-labelledby="md-loggers" aria-busy={busy}>{heading}
    {list.length > 1 && <label className="md-field"><span>{say(locale, "Logger to show", "表示するロガー")}</span>
      <select value={data.chosen.key} onChange={(event) => void open(event.target.value)}>{list.map(one => <option key={one.key} value={one.key}>{fullName(one)}</option>)}</select></label>}
    {failed}
    <LoggerView key={data.chosen.key} data={data} locale={locale} />
    <details><summary>{label}</summary><div className="md-table" tabIndex={0} role="region" aria-label={label}><table>
      <thead><tr>{[say(locale, "Site", "地点"), say(locale, "Logger", "ロガー"), say(locale, "First and last", "最初と最後"), say(locale, "Readings", "記録数"), say(locale, "Interval", "記録間隔"), say(locale, "Mean (°C)", "平均（°C）"), say(locale, "Lowest", "最低"), say(locale, "Highest", "最高")].map(head => <th key={head} scope="col">{head}</th>)}</tr></thead>
      <tbody>{list.map(one => <tr key={one.key}><th scope="row">{one.site}</th><td>{loggerName(one) || "–"}</td><td>{[...new Set([one.first, one.last])].join(" – ")}</td><td>{count(one.readings)}</td><td>{one.interval ? every(one.interval, locale) : "–"}</td><td>{one.mean}</td><td>{one.min}</td><td>{one.max}</td></tr>)}</tbody></table></div></details>
  </section>;
}
