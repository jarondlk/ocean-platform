import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { createCatalogueClient } from "../src/catalogue-service.ts";
import { formatBytes, matchSource, parseFileList, parseRegister, sourceRecordId, sourceRecordUrl } from "../src/source-register.ts";

const committed = JSON.parse(readFileSync(new URL("../../catalogue_sources/register.json", import.meta.url), "utf8"));

test("the committed register parses and every catalogue family has a source", () => {
  const register = parseRegister(committed);
  assert.ok(register);
  for (const family of ["ctd", "metagenome", "remote_sensing", "edna_metabarcoding"]) assert.ok(matchSource(register, { source_family: family as never }));
});

test("an ANEMONE project gets its own entry, an unknown project the whole source", () => {
  const register = parseRegister(committed)!;
  assert.equal(matchSource(register, { source_family: "edna_metabarcoding" }, "2022EarthWatch")?.id, "anemone-2022earthwatch");
  assert.equal(matchSource(register, { source_family: "edna_metabarcoding" }, "1999Unknown")?.id, "anemone");
  assert.equal(matchSource(register, { source_family: null as never }), null);
});

test("unrecorded facts stay null and malformed registers are refused", () => {
  const register = parseRegister(committed)!;
  assert.ok(register.entries.every(entry => entry.licence === null));
  const broken = structuredClone(committed); broken.entries[0].licence = "CC-BY";
  assert.equal(parseRegister(broken), null);
  assert.equal(parseRegister({ ...committed, schema_version: "other" }), null);
});

test("file lists must answer the id that was asked for", () => {
  const list = { id: "ctd-onagawa", set_sha256: "a".repeat(64), tsv: "x\n" };
  assert.deepEqual(parseFileList(list, "ctd-onagawa"), list);
  assert.equal(parseFileList(list, "metagenome"), null);
});

test("sizes read naturally", () => {
  assert.equal(formatBytes(512, "en"), "512 B");
  assert.equal(formatBytes(28_804_143_532, "en"), "28.8 GB");
});

test("the client posts to the register routes and refuses bad replies", async () => {
  const seen: string[] = [];
  const client = createCatalogueClient({ fetcher: async (path, init) => {
    seen.push(`${path} ${init?.body}`);
    const body = path.endsWith("/files") ? { id: "ctd-onagawa", set_sha256: "b".repeat(64), tsv: "t\n" } : committed;
    return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  } });
  assert.equal((await client.sources!()).entries.length, committed.entries.length);
  assert.equal((await client.sourceFiles!("ctd-onagawa")).tsv, "t\n");
  assert.deepEqual(seen, ["/catalogue/sources {}", '/catalogue/sources/files {"id":"ctd-onagawa"}']);
  await assert.rejects(client.sourceFiles!("metagenome"), { code: "invalid_response" });
  const failing = createCatalogueClient({ fetcher: async () => new Response("{}", { status: 503 }) });
  await assert.rejects(failing.sources!(), { code: "catalogue_unavailable" });
});

test("chat-only records never stand in for catalogue objects", () => {
  const register = parseRegister(committed)!;
  assert.equal(matchSource(register, { source_family: "ctd" })?.id, "ctd-onagawa");
  const stations = register.entries.find(e => e.id === "ctd-stations")!;
  assert.equal(stations.match, null);
  assert.deepEqual(stations.same_origin, ["ctd-onagawa"]);
  assert.equal(register.entries.find(e => e.id === "mur-sst-erddap")!.files, null);
});

test("source record addresses accept register ids only", () => {
  assert.equal(sourceRecordUrl("ctd-stations"), "/?view=catalogue&source=ctd-stations");
  for (const bad of [undefined, "", "../x", "a b", "javascript:alert(1)", 3]) assert.equal(sourceRecordUrl(bad), null);
  assert.equal(sourceRecordId("?view=catalogue&source=anemone"), "anemone");
  assert.equal(sourceRecordId("?view=catalogue&source=%2E%2E"), null);
});

test("the assistant data version is optional but checked", () => {
  assert.ok(parseRegister({ ...committed, assistant_data: null }));
  assert.ok(parseRegister({ ...committed, assistant_data: { set_sha256: "c".repeat(64), count: 7, bytes: 10 } }));
  assert.equal(parseRegister({ ...committed, assistant_data: { set_sha256: "nope", count: 7, bytes: 10 } }), null);
});
