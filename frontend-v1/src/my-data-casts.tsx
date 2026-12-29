"use client";
/** The casts of a person's own CTD dataset: its stations, and one cast at a time drawn against depth. */
import { useCallback, useEffect, useMemo, useRef, useState, type PointerEvent } from "react";
import type { Locale } from "./model";
import { decimals } from "./edna-model";
import { off } from "./page-hooks";
import { failureText, measurementName, say, type Cast, type Casts, type Failure, type MyDataClient, type Profile } from "./my-data";

const number = (value: number, unit?: string | null) => value.toLocaleString("en", { maximumFractionDigits: decimals(unit, 4), useGrouping: false });
const withUnit = (name: string, unit: string | null, locale: Locale) => unit ? say(locale, `${measurementName(name, locale)} (${unit})`, `${measurementName(name, locale)}（${unit}）`) : measurementName(name, locale);

/** Round steps from at or below `low` to at or above `high`. */
export function ticks(low: number, high: number, about: number): number[] {
  const span = high - low || Math.abs(high) * 0.02 || 1, rough = span / about, power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map(n => n * power).find(n => n >= rough * 0.999)!;
  const first = Math.floor(low / step + 1e-9), last = Math.max(first + 1, Math.ceil(high / step - 1e-9));
  return Array.from({ length: last - first + 1 }, (_, i) => Number(((first + i) * step).toPrecision(12)));
}

const W = 260, H = 300, L = 38, T = 26, B = 8;
/** One measurement against depth, on its own scale. `at` marks one depth, the same in every chart of the cast. */
export function ProfileChart({ name, unit, depths, values, at, onAt, locale }: { name: string; unit: string | null; depths: number[]; values: (number | null)[]; at: number | null; onAt: (at: number | null) => void; locale: Locale }) {
  const title = withUnit(name, unit, locale), found = values.filter((v): v is number => v !== null);
  if (!found.length) return null;
  const low = Math.min(...found), high = Math.max(...found), fine = decimals(unit) > 3, R = fine ? 26 : 14, across = ticks(low, high, fine ? 2 : 3), down = ticks(0, Math.max(...depths), 5);
  const x = (v: number) => L + (v - across[0]) / (across.at(-1)! - across[0]) * (W - L - R), y = (d: number) => T + d / down.at(-1)! * (H - T - B);
  // A gap in the measurements stays a gap in the line.
  const runs: [number, number][][] = [[]];
  values.forEach((v, i) => { if (v === null) { if (runs.at(-1)!.length) runs.push([]); } else runs.at(-1)!.push([x(v), y(depths[i])]); });
  const dots = values.length <= 40 ? runs.flat() : runs.filter(run => run.length === 1).flat();
  const point = (event: PointerEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect(), depth = ((event.clientY - box.top) / box.height * H - T) / (H - T - B) * down.at(-1)!;
    let nearest = 0; depths.forEach((d, i) => { if (Math.abs(d - depth) < Math.abs(depths[nearest] - depth)) nearest = i; });
    onAt(nearest);
  };
  const value = at === null ? null : values[at];
  return <figure className="md-profile"><figcaption>{title}<span aria-hidden="true">{at === null ? "\u00a0" : `${value === null ? "–" : number(value, unit)} · ${number(depths[at])} m`}</span></figcaption>
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={say(locale, `${title} by depth: ${number(low, unit)} to ${number(high, unit)}, from ${number(depths[0])} to ${number(depths.at(-1)!)} m`, `${title}の深さ方向の変化：${number(low, unit)}～${number(high, unit)}、水深${number(depths[0])}～${number(depths.at(-1)!)} m`)}
      onPointerMove={point} onPointerDown={point} onPointerLeave={() => onAt(null)}>
      {across.map(v => <g key={v}><line className="md-grid" x1={x(v)} x2={x(v)} y1={T} y2={H - B} /><text x={x(v)} y={T - 8} textAnchor="middle">{number(v, unit)}</text></g>)}
      {down.map(d => <g key={d}><line className="md-grid" x1={L} x2={W - R} y1={y(d)} y2={y(d)} /><text x={L - 6} y={y(d) + 4} textAnchor="end">{number(d)}</text></g>)}
      {runs.filter(run => run.length > 1).map((run, i) => <polyline key={i} points={run.map(([a, b]) => `${a.toFixed(1)},${b.toFixed(1)}`).join(" ")} />)}
      {dots.map(([a, b], i) => <circle key={i} cx={a} cy={b} r={2.5} />)}
      {at !== null && <line className="md-at" x1={L} x2={W - R} y1={y(depths[at])} y2={y(depths[at])} />}
      {at !== null && value !== null && <circle className="md-at-dot" cx={x(value)} cy={y(depths[at])} r={4.5} />}
    </svg></figure>;
}

/** One cast: a chart for each measurement, and the same numbers as a table. */
export function ProfileView({ profile, locale }: { profile: Profile; locale: Locale }) {
  const [at, setAt] = useState<number | null>(null), [open, setOpen] = useState(false);
  const shown = profile.measurements.filter(m => m.values.some(v => v !== null)), none = profile.measurements.filter(m => !shown.includes(m));
  return <>
    {(profile.every > 1 || none.length > 0) && <p className="md-muted">{profile.every > 1 && say(locale, ` This cast has ${profile.depths.toLocaleString("en")} rows: one in ${profile.every} is shown.`, ` この観測は${profile.depths.toLocaleString("en")}行あるため、${profile.every}行に1行を表示しています。`)}
      {none.length > 0 && say(locale, ` No values in this cast: ${none.map(m => measurementName(m.name, locale)).join(", ")}.`, ` この観測に値がない項目：${none.map(m => measurementName(m.name, locale)).join("、")}。`)}</p>}
    <div className="md-profiles">{shown.map(m => <ProfileChart key={m.name} name={m.name} unit={m.unit} depths={profile.depthsAt} values={m.values} at={at} onAt={setAt} locale={locale} />)}</div>
    <details onToggle={(event) => setOpen(event.currentTarget.open)}><summary>{say(locale, "Numbers of this cast", "この観測の数値")}</summary>
      {open && <div className="md-table" tabIndex={0} role="region" aria-label={say(locale, "Numbers of this cast", "この観測の数値")}><table><thead><tr><th scope="col">{withUnit("depth_m", "m", locale)}</th>{shown.map(m => <th key={m.name} scope="col">{withUnit(m.name, m.unit, locale)}</th>)}</tr></thead>
        <tbody>{profile.depthsAt.map((depth, i) => <tr key={i}><th scope="row">{number(depth)}</th>{shown.map(m => <td key={m.name}>{m.values[i] === null ? "–" : number(m.values[i]!, m.unit)}</td>)}</tr>)}</tbody></table></div>}</details>
  </>;
}

/** Stations in the order of their names, each with its casts, oldest first. */
export function byStation(casts: readonly Cast[]): [string, Cast[]][] {
  const found = new Map<string, Cast[]>();
  for (const cast of casts) found.set(cast.station, [...(found.get(cast.station) ?? []), cast]);
  return [...found].sort(([a], [b]) => a.localeCompare(b, "ja", { numeric: true }));
}

export function CastPanel({ id, locale, client, lost }: { id: string; locale: Locale; client: MyDataClient; lost: (reason: Failure) => void }) {
  const [data, setData] = useState<Casts | null>(null), [busy, setBusy] = useState(false), [failure, setFailure] = useState<Failure | null>(null);
  const turn = useRef(0), seen = useRef(new Map<string, Casts>()), asked = useRef<string | undefined>(undefined);
  const open = useCallback(async (key?: string) => {
    const mine = ++turn.current, known = key && seen.current.get(key);
    asked.current = key; setFailure(null);
    if (known) { setBusy(false); setData(known); return; }
    setBusy(true);
    const result = await client.casts(id, key);
    if (mine !== turn.current) return;
    setBusy(false);
    if (!result.ok) { lost(result.reason); setFailure(result.reason); return; }
    seen.current.set(result.value.profile.key, result.value); setData(result.value);
  }, [client, id, lost]);
  useEffect(() => { void open(); return () => { turn.current += 1; }; }, [open]);
  const stations = useMemo(() => byStation(data?.casts ?? []), [data?.casts]);
  const heading = <h2 id="md-casts">{say(locale, "Casts", "観測")}</h2>;
  const failed = failure && <div className="md-notice is-error" role="alert"><p>{failureText(failure, locale)}</p><button type="button" className="button secondary" onClick={() => void open(asked.current)}>{say(locale, "Try again", "再試行")}</button></div>;
  if (!data) return <section className="md-panel" aria-labelledby="md-casts">{heading}{failed || <p className="md-muted" role="status">{say(locale, "Loading…", "読み込み中…")}</p>}</section>;
  const order = stations.flatMap(([, casts]) => casts), now = order.findIndex(cast => cast.key === data.profile.key);
  const label = (cast: Cast) => [cast.date, cast.cast, `${number(cast.max_depth)} m`].filter(Boolean).join(" · ");
  return <section className="md-panel" aria-labelledby="md-casts" aria-busy={busy}>{heading}
    <details><summary>{say(locale, `Stations (${stations.length})`, `観測点（${stations.length}）`)}</summary><div className="md-table"><table>
      <thead><tr><th scope="col">{say(locale, "Station", "観測点")}</th><th scope="col">{say(locale, "Casts", "観測回数")}</th><th scope="col">{say(locale, "First and last", "最初と最後")}</th><th scope="col">{say(locale, "Deepest", "最大水深")}</th></tr></thead>
      <tbody>{stations.map(([station, casts]) => <tr key={station}><td><button type="button" className="text-button" onClick={() => void open(casts[0].key)}>{station}</button></td><td>{casts.length}</td><td>{[...new Set([casts[0].date, casts.at(-1)!.date])].join(" – ")}</td><td>{number(Math.max(...casts.map(c => c.max_depth)))} m</td></tr>)}</tbody></table></div></details>
    <div className="md-cast"><label className="md-field"><span>{say(locale, "Cast to show", "表示する観測")}</span>
      <select value={data.profile.key} onChange={(event) => void open(event.target.value)}>{stations.map(([station, casts]) => <optgroup key={station} label={station}>{casts.map(cast => <option key={cast.key} value={cast.key}>{label(cast)}</option>)}</optgroup>)}</select></label>
      <div className="md-actions"><button type="button" className="text-button" {...off(now <= 0)} onClick={() => { if (now > 0) void open(order[now - 1].key); }}>{say(locale, "Previous", "前へ")}</button>
        <button type="button" className="text-button" {...off(now < 0 || now >= order.length - 1)} onClick={() => { if (now >= 0 && now < order.length - 1) void open(order[now + 1].key); }}>{say(locale, "Next", "次へ")}</button></div></div>
    {data.total > data.casts.length && <p className="md-muted">{say(locale, `Only the first ${data.casts.length.toLocaleString("en")} of ${data.total.toLocaleString("en")} casts are listed.`, `${data.total.toLocaleString("en")}回の観測のうち、最初の${data.casts.length.toLocaleString("en")}回のみ表示しています。`)}</p>}
    {failed}
    <h3 className="md-cast-name" aria-live="polite">{data.profile.station} · {label(data.profile)}</h3>
    <ProfileView key={data.profile.key} profile={data.profile} locale={locale} />
  </section>;
}
