import assert from "node:assert/strict";
import test from "node:test";
import { load, open } from "./draw.ts";

const render = async (component: any, props: object) => (await open(component, props)).html().replaceAll("&#x27;", "'");
const go = () => undefined;

const site = { id: "Bise", name: "Bise", codes: ["BIS"], projects: ["P"], lat: 26.7, lon: 127.9, samples: 1, taxa: 0, first: "2020-06-03", last: "2020-06-03",
  samples_by_month: [{ month: "2020-06", samples: 1 }], taxa_found: [], taxa_listed: 0, temperature: [], limits: [], sources: [] };
const taxon = { name: "Takifugu", rank: "genus", class: null, order: null, family: null, genus: "Takifugu", samples_detected: 2, sites: 0, first: "2020-06-03", last: "2020-06-03",
  samples_total: 4, share: 0.5, by_year: [], by_month: [], sites_detected: [], limits: [], sources: [] };

test("OCEAN's site and species pages say that days are counted in UTC", async () => {
  const { SiteView, TaxonView } = load("edna-pages");
  for (const [view, page] of [[SiteView, site], [TaxonView, taxon]]) {
    const en = await render(view, { page, locale: "en", go });
    assert.match(en, /Days and months are counted in UTC\. A sample taken in Japan before 9:00/); assert.doesNotMatch(en, /as for OCEAN's data/);
    assert.match(await render(view, { page, locale: "ja", go }), /日付と月は、UTC（協定世界時）で数えます。/);
  }
  assert.match(load("my-data").utcDays("en"), /counted in UTC, as for OCEAN's data\./);
});

test("only a page above species says where its species are counted", async () => {
  const { TaxonView } = load("edna-pages"), draw = (rank: string, locale: string) => render(TaxonView, { page: { ...taxon, rank }, locale, go });
  for (const rank of ["genus", "family"]) {
    assert.match(await draw(rank, "en"), /Detections identified further, for example to a species, are counted under that name and not here\./);
    assert.match(await draw(rank, "ja"), /種などさらに詳しく同定された検出は、その名前で数え、ここには含めていません。/);
  }
  assert.doesNotMatch(await draw("species", "en"), /identified further/);
});

test("a chat map with sites that share a circle explains the +", async () => {
  const { AnswerFigures } = load("answer-figures-view");
  const draw = (label: string, locale: string) => render(AnswerFigures, { figures: [{ kind: "map", taxon: "Takifugu", points: [{ label, lat: 26, lon: 127, samples: 3, detected: 1 }] }], locale });
  assert.match(await draw("Bise +2", "en"), /“\+2” after a name means that the circle also holds two more sites, at the same position or up to about 40 km apart/); assert.match(await draw("Bise +2", "ja"), /同じ位置または約40 km以内にある2地点も同じ円に/);
  const { joinedNote, placeNote } = load("answer-figures"), points = [{ label: "Top +1", lat: 38, lon: 141, samples: 2 }];
  assert.match(joinedNote({ kind: "map", points }, "en", true), /two more sites at the same position\./);
  const top = (place: string) => ({ kind: "top", place, samples: 9, taxa: [{ taxon: "a", detected: 2 }, { taxon: "b", detected: 1 }] });
  assert.match(await render(AnswerFigures, { figures: [top("SagamigawaSt1 +39")], locale: "en" }), /samples of two more sites are included/);
  assert.equal(placeNote(top("Mutsu Bay"), "en"), ""); assert.match(placeNote(top("A +2"), "ja"), /ほかの2地点の試料も含む/);
  assert.doesNotMatch(await draw("Bise", "en"), /after a name/);
});
