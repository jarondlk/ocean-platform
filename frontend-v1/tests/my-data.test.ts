import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { acceptAll, addUrl, anemoneBundle, createMyDataClient, datasetUrl, examplesText, failureText, fieldName, fileSize, listUrl, ownSource, placeFrom, problemText, TEMPLATES, type Failure, type NameRow, type Problem } from "../src/my-data.ts";

const id = "0123456789abcdef0123456789abcdef";
const dataset = { id, name: "Bay", kind: "edna", status: "draft", version: 1, created: "", updated: "", summary: {}, bytes: 0, details: {}, report: { ok: false, problems: [], summary: {} }, files: [] };

test("page addresses round-trip and anything unexpected opens the list", () => {
  assert.deepEqual(placeFrom(datasetUrl(id).slice(1)), { page: "dataset", id });
  assert.deepEqual(placeFrom(addUrl().slice(1)), { page: "add" });
  for (const search of [listUrl().slice(1), "?view=data&dataset=../x", "?view=data&dataset=ABC", ""]) assert.deepEqual(placeFrom(search), { page: "list" });
});

test("every code the check can report has its own words in both languages", () => {
  const source = ["checks", "layouts", "excel"].map(name => readFileSync(new URL(`../../api/user_data_${name}.py`, import.meta.url), "utf8")).join("\n");
  const codes = new Set([...source.matchAll(/report\.add\("([a-z_]+)"/g), ...source.matchAll(/None, "([a-z_]+)"/g), ...source.matchAll(/Broken\("([a-z_]+)"/g)].map(m => m[1]));
  assert.ok(codes.size > 32, String(codes.size));
  for (const code of codes) for (const locale of ["en", "ja"] as const) {
    const text = problemText({ code, level: "error", file: "samples", column: "reads", to: "site", count: 2, examples: [] }, locale);
    assert.doesNotMatch(text, /needs a look|確認が必要な点/, code); assert.doesNotMatch(text, /undefined|#/, code);
  }
  assert.match(problemText({ code: "far_from_site", level: "warning", file: "profiles", count: 2, examples: [] }, "en"), /station's other casts/);
  assert.match(problemText({ code: "read_as", level: "note", file: "profiles", column: "DO", to: "oxygen", count: 1, examples: [] }, "ja"), /溶存酸素として/);
  assert.match(problemText({ code: "new_code", level: "error", file: "samples", count: 1, examples: [] }, "en"), /needs a look/);
});

test("only the files OCEAN reads leave the computer, with their folders", async () => {
  const file = (path: string, size = 10) => ({ name: path.split("/").at(-1), webkitRelativePath: path, size }) as unknown as File;
  const read: string[] = [], reader = async (f: File) => { read.push(f.name); return "QUJD"; };
  const good = [file("2024松島/s1/sample.tsv.xz"), file("2024松島/s1/community_qc3nn_target.tsv.xz")];
  const bundle = await anemoneBundle([...good, file("2024松島/s1/s1.forward.fastq.xz", 9e9), file("2024松島/s1/community_qc_target.tsv.xz"), file("2024松島/s1/README.txt")], reader);
  assert.ok(bundle.ok); assert.deepEqual(read.sort(), ["README.txt", "community_qc3nn_target.tsv.xz", "sample.tsv.xz"]);
  assert.deepEqual(JSON.parse(atob(bundle.value)), { "2024松島/s1/sample.tsv.xz": "QUJD", "2024松島/s1/community_qc3nn_target.tsv.xz": "QUJD", "2024松島/s1/README.txt": "QUJD" });
  const refused = async (files: File[], how = reader) => { const result = await anemoneBundle(files, how); return result.ok || result.reason; };
  assert.equal(await refused([file("a/fish.csv")]), "anemone_no_samples"); assert.equal(await refused(good.slice(0, 1)), "anemone_no_species");
  assert.equal(await refused([...good, file("b/sample.tsv.xz", 8 * 1024 * 1024)]), "anemone_too_large"); assert.equal(await refused(good, async () => "A".repeat(6e6)), "anemone_too_large");
  assert.equal(await refused(good, async () => { throw new Error("gone"); }), "unavailable");
});

test("every way a folder can fail has its own words", () => {
  const source = readFileSync(new URL("../../api/user_data_anemone.py", import.meta.url), "utf8"), codes = new Set([...source.matchAll(/Unreadable\("([a-z_]+)"/g)].map(m => m[1]));
  assert.equal(codes.size, 4);
  for (const code of codes) for (const locale of ["en", "ja"] as const) assert.match(failureText(code as Failure, locale), /folder|フォルダ|1つのデータセット/, code);
});

test("problems count rows and point at examples", () => {
  const read: Problem = { code: "read_as", level: "note", file: "samples", column: "Station", to: "site", count: 1, examples: [] };
  assert.equal(problemText(read, "en"), "“Station” was read as site."); assert.equal(problemText(read, "ja"), "「Station」をsiteとして読み取りました。");
  const stray: Problem = { code: "unknown_sample_column", level: "error", file: "detections", column: "…", count: 7, examples: [] };
  assert.match(problemText(stray, "en"), /^7 more columns/); assert.match(problemText({ ...stray, column: "S9" }, "en"), /“S9”/);
  const problem: Problem = { code: "bad_reads", level: "error", file: "detections", count: 1200, examples: [{ row: 3, value: "1.5" }, { row: 9 }] };
  assert.match(problemText(problem, "en"), /^1,200 rows/); assert.match(problemText({ ...problem, count: 1 }, "en"), /^1 row where/);
  assert.equal(examplesText(problem, "en"), "Rows 3 (1.5), 9…"); assert.equal(examplesText({ ...problem, count: 1, examples: [{ row: 3 }] }, "en"), "Row 3");
});

test("satellite temperature is only asked for by its own call, and refusals have words", async () => {
  const calls: [string, any][] = [];
  const client = (response: () => Response) => createMyDataClient(async (path, init) => { calls.push([path, init]); return response(); });
  const satellite = { source: "mur", total: 2, done: 1, found: 1, later: 0 };
  const answer = await client(() => Response.json({ dataset: { ...dataset, satellite } })).satellite(id, true);
  assert.ok(answer.ok); assert.deepEqual(answer.value.satellite, satellite);
  assert.deepEqual([calls[0][0], JSON.parse(calls[0][1].body)], ["/my-data/satellite", { id, on: true }]);
  for (const [status, code] of [[409, "too_many_lookups"], [503, "satellite_unavailable"]] as const) {
    const refused = await client(() => Response.json({ error: { code } }, { status })).satellite(id, true);
    assert.deepEqual(refused, { ok: false, reason: code });
    for (const locale of ["en", "ja"] as const) assert.ok(failureText(code, locale).length > 10);
  }
});

test("replacing a saved dataset's files says so, and only a check carries a time zone", async () => {
  const sent: [string, any][] = [];
  const client = createMyDataClient(async (path, init) => { sent.push([path, JSON.parse(String(init!.body))]); return Response.json({ dataset }); });
  await client.upload(id, "samples", "a.csv", "YQ=="); await client.upload(id, "samples", "a.csv", "YQ==", true);
  assert.equal("replace" in sent[0][1], false); assert.equal(sent[1][1].replace, true);
  await client.replace(id, "check", "UTC"); await client.replace(id, "check", null); await client.replace(id, "use"); await client.replace(id, "cancel");
  assert.deepEqual(sent.slice(2), [["/my-data/replace", { id, action: "check", time_zone: "UTC" }], ["/my-data/replace", { id, action: "check", time_zone: null }],
    ["/my-data/replace", { id, action: "use" }], ["/my-data/replace", { id, action: "cancel" }]]);
  await client.satellite(id, true, 3); assert.deepEqual(sent.at(-1)![1], { id, on: true, version: 3 });
  await client.satellite(id, true, 3, "blended"); assert.deepEqual(sent.at(-1)![1], { id, on: true, version: 3, source: "blended" });
});

test("the client sends only POST requests and turns refusals into plain reasons", async () => {
  const calls: [string, any][] = [];
  const client = (response: () => Response) => createMyDataClient(async (path, init) => { calls.push([path, init]); return response(); });
  const good = await client(() => Response.json({ dataset })).upload(id, "samples", "x".repeat(300), "YQ==");
  assert.ok(good.ok); assert.equal(calls[0][0], "/my-data/upload"); assert.equal(calls[0][1].method, "POST");
  assert.equal(JSON.parse(calls[0][1].body).filename.length, 255);
  const refused = (status: number, code = "") => client(() => Response.json({ error: { code } }, { status })).get(id);
  for (const [status, code, reason] of [[401, "", "access"], [403, "", "access"], [404, "", "missing"], [413, "", "too_large"], [429, "", "busy"], [409, "storage_full", "storage_full"], [409, "odd", "unavailable"], [503, "", "unavailable"]] as const)
    assert.deepEqual(await refused(status, code), { ok: false, reason });
  assert.deepEqual(await client(() => Response.json({})).get(id), { ok: false, reason: "unavailable" });
  assert.deepEqual(await createMyDataClient(async () => { throw new Error("offline"); }).list(), { ok: false, reason: "unavailable" });
  assert.notEqual(failureText("missing", "en"), failureText("missing", "ja"));
});

test("templates include a sample with no detections, and sizes read naturally", () => {
  const ids = (text: string) => new Set(text.trim().split("\r\n").slice(1).map(line => line.split(",")[0]));
  const detected = ids(TEMPLATES.detections); assert.ok([...ids(TEMPLATES.samples)].some(sample => !detected.has(sample)));
  assert.deepEqual([500, 2048, 5 * 1024 * 1024].map(fileSize), ["500 B", "2 KB", "5.0 MB"]);
});

test("accepting every suggestion answers only open ones and stays a small request", async () => {
  const known = (name: string) => ({ name, rank: "species", family: null });
  const row = (name: string, status: NameRow["status"], suggestion: string | null): NameRow => ({ name, samples: 1, status, match: null, suggestion: suggestion ? known(suggestion) : null });
  assert.deepEqual(acceptAll([row("a", "ask", "A"), row("b", "kept", "B"), row("c", "unknown", null), row("d", "same", null)]), { a: "A" });
  const many = acceptAll(Array.from({ length: 2000 }, (_, i) => row(`${i} ${"x".repeat(100)}`, "ask", "Sebastes inermis")));
  assert.ok(JSON.stringify(many).length < 60_000);
  let sent: any;
  await createMyDataClient(async (_path, init) => { sent = JSON.parse(String(init?.body)); return Response.json({ dataset }); }).update(id, { names: { a: null } });
  assert.deepEqual(sent, { id, names: { a: null } });
});

test("a CTD dataset is created as one, its units go alone, and a cast is opened by its key", async () => {
  const sent: [string, any][] = [];
  const profile = { key: "0123456789abcdef", cast: "C1", station: "S", date: "2024-06-01", lat: null, lon: null, depths: 2, max_depth: 5, every: 1, depth_values: [1, 5], measurements: [{ name: "temperature", unit: "°C", values: [17, null] }] };
  const client = createMyDataClient(async (path, init) => { sent.push([path, JSON.parse(String(init!.body))]); return Response.json(path.endsWith("/casts") ? { casts: [], total: 1, profile } : { dataset }); });
  await client.create("A"); await client.create("A", "ctd"); assert.deepEqual(sent.map(s => s[1].kind), ["edna", "ctd"]);
  await client.update(id, { units: { salinity: "PSU" } }); assert.deepEqual(sent.at(-1)![1], { id, units: { salinity: "PSU" } });
  await client.replace(id, "check", "UTC", { salinity: null }); assert.deepEqual(sent.at(-1)![1], { id, action: "check", time_zone: "UTC", units: { salinity: null } });
  const opened = await client.casts(id, profile.key); assert.ok(opened.ok); assert.deepEqual(opened.value.profile.depthsAt, [1, 5]);
  assert.deepEqual(sent.at(-1), ["/my-data/casts", { id, key: profile.key }]);
  assert.equal((await createMyDataClient(async () => Response.json({ casts: [] })).casts(id)).ok, false);
});

test("a logger is opened by its key, and an answer without its days is refused", async () => {
  const one = { key: "0123456789abcdef", site: "Bay", logger: "", depths: [], readings: 1, interval: null, first: "2024-06-01", last: "2024-06-01", mean: 16, min: 16, max: 16 }, daily = { date: ["2024-06-01"], readings: [1], mean: [16], min: [16], max: [16] };
  const sent: unknown[] = [], answer = (value: object) => createMyDataClient(async (path, init) => { sent.push([path, JSON.parse(String(init!.body))]); return Response.json(value); }).logger(id, one.key);
  const opened = await answer({ loggers: [one], zone: "UTC", chosen: one.key, days: 1, daily }); assert.ok(opened.ok); assert.equal(opened.value.chosen.site, "Bay");
  assert.deepEqual(sent, [["/my-data/logger", { id, key: one.key }]]);
  for (const wrong of [{ loggers: [one], chosen: "x", daily }, { loggers: [one], chosen: one.key }, {}]) assert.equal((await answer(wrong)).ok, false);
});

test("a person's own site opens as a site page marked as theirs", async () => {
  const page = { name: "Bay", samples: 2, samples_by_month: [], taxa_found: [], temperature: [], dataset: id, dataset_name: "Survey", unmatched: 3 };
  const client = createMyDataClient(async (path) => Response.json(path.endsWith("/sites") ? { sites: [{ dataset: id, dataset_name: "Survey", key: "0123456789abcdef", site: "Bay", samples: 2 }] } : page));
  const opened = await client.site(id, "0123456789abcdef"); assert.ok(opened.ok);
  assert.equal(opened.value.id, `my:${id}:0123456789abcdef`); assert.deepEqual(opened.value.own, { dataset: id, name: "Survey", unmatched: 3, method: "", collectedBy: "" });
  const sites = await client.sites(); assert.ok(sites.ok && sites.value.length === 1);
  const found = createMyDataClient(async () => Response.json({ name: "Mugil cephalus", datasets: [] }));
  assert.deepEqual(await found.taxon("Mugil cephalus"), { ok: true, value: [] }); assert.equal((await found.taxon("Another fish")).ok, false);
  assert.deepEqual(await createMyDataClient(async () => Response.json({ name: "Bay" })).site(id, "Bay"), { ok: false, reason: "unavailable" });
});

test("only a source that is one of the person's datasets counts as theirs", () => {
  assert.equal(ownSource("my-data-" + id), id);
  for (const other of ["anemone", "my-data-", "my-data-x", id, null, undefined]) assert.equal(ownSource(other), null);
});

test("own CTD stations come back under their address, with the dataset they are from", async () => {
  const dataset = "a".repeat(32), key = "b".repeat(16), cast = "c".repeat(16), address = `my:${dataset}:${key}`, sent: unknown[] = [];
  const answer = (value: unknown) => createMyDataClient(async (path, init) => { sent.push([path, JSON.parse(String(init?.body))]); return Response.json(value); });
  const page = { id: key, area: "", station: "Bay", casts: 1, measures: [{ id: "temperature", unit: "°C", casts: 1 }], limits: [], sources: [], cast_list: [{ id: cast, label: "C1", date: "2024-06-01" }],
    near_surface: { depth_m: 2, series: { temperature: [] } }, dataset_name: "Casts", method: "", collected_by: "Me" };
  const opened = await answer(page).station(dataset, key);
  assert.ok(opened.ok); assert.equal(opened.value.id, address); assert.deepEqual(opened.value.own, { dataset, name: "Casts", method: "", collectedBy: "Me" });
  const profile = { station: key, id: cast, date: "2024-06-01", readings: 1, one_way: true, depth: [1], measures: [{ id: "temperature", unit: "°C", readings: 1, values: [17] }] };
  const drawn = await answer(profile).stationCast(dataset, key, cast);
  assert.ok(drawn.ok); assert.equal(drawn.value.station, address);
  assert.deepEqual(sent, [["/my-data/station", { id: dataset, key }], ["/my-data/station-cast", { id: dataset, key, cast }]]);
  // An answer about another station is refused.
  assert.equal((await answer({ ...page, id: cast }).station(dataset, key)).ok, false); assert.equal((await answer({ ...profile, station: cast }).stationCast(dataset, key, cast)).ok, false);
});

test("column choices are sent as they are, and the new files' with their check", async () => {
  const sent: unknown[] = [], client = createMyDataClient(async (_path, init) => { sent.push(JSON.parse(String(init?.body))); return Response.json({ dataset }); });
  await client.update(id, { columns: { samples: { site: "spot", lat: "" } } });
  await client.replace(id, "check", "UTC", undefined, undefined, { samples: { site: null } });
  assert.deepEqual(sent, [{ id, columns: { samples: { site: "spot", lat: "" } } }, { id, action: "check", time_zone: "UTC", columns: { samples: { site: null } } }]);
  // A change of a unit or column says nothing about the time zone, which another tab may have changed.
  await client.replace(id, "check", undefined, { salinity: "PSU" }); assert.deepEqual(sent.at(-1), { id, action: "check", units: { salinity: "PSU" } });
  await client.replace(id, "check", undefined, undefined, undefined, { detections: { "not:pH": "" } }); assert.deepEqual(sent.at(-1), { id, action: "check", columns: { detections: { "not:pH": "" } } });
});

test("every column a person can choose has a name in both languages", () => {
  for (const field of ["sample_id", "site", "collected_at", "time", "lat", "lon", "water_temp_c", "volume_ml", "device", "is_control", "project", "taxon", "reads", "cast_id", "station", "date", "depth_m", "temperature"])
    { assert.notEqual(fieldName(field, "en"), field); assert.match(fieldName(field, "ja"), /[ぁ-んァ-ヶ一-龠]/); }
});
