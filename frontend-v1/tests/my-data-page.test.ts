import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";
import * as ednaModel from "../src/edna-model.ts";
import * as myData from "../src/my-data.ts";

const require = createRequire(import.meta.url);
function load(file: string, deps: Record<string, unknown> = {}) {
  const module = { exports: {} as Record<string, any> };
  const code = ts.transpileModule(readFileSync(new URL(`../src/${file}`, import.meta.url), "utf8"), { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX } }).outputText;
  new Function("require", "module", "exports", code)((name: string) => name.endsWith(".css") ? {} : deps[name] ?? require(name), module, module.exports);
  return module.exports;
}
const maps: any[] = [];
const { aroundJapan } = load("catalogue-map.tsx");
const page = load("my-data-page.tsx", { "./my-data": myData, "./edna-model": ednaModel, "./catalogue-map": { aroundJapan, CatalogueMap: (props: any) => { maps.push(props); return null; } } });
const render = (component: any, props: object) => renderToStaticMarkup(React.createElement(component, props as any)).replaceAll("&quot;", '"');

test("the check shows where each site is, and says which are not near Japan or have no place", () => {
  const sites = [{ site: "Bay", samples: 3, lat: 38.3, lon: 141.5 }, { site: "Cape", samples: 1, lat: 38.2, lon: -141.4 }, { site: "Pier", samples: 1, lat: null, lon: null }];
  const en = render(page.SiteMap, { sites, locale: "en" }), ja = render(page.SiteMap, { sites, locale: "ja" });
  assert.deepEqual(maps[0].layers.sites.map((s: any) => [s.lat, s.lon, s.count, s.own]), [[38.3, 141.5, 3, true], [38.2, -141.4, 1, true]]);
  assert.match(en, /Not near Japan: Cape \(38\.2, -141\.4\)\./); assert.match(en, /1 site isn.*t on the map/); assert.match(en, /<td>Pier<\/td><td>–<\/td>/);
  assert.match(ja, /日本周辺にない地点：Cape/); assert.match(ja, /1地点は/);
  assert.equal(render(page.SiteMap, { sites: sites.slice(0, 1), locale: "en" }).includes("Not near Japan"), false);
  for (const none of [undefined, [], sites.slice(2)]) assert.equal(render(page.SiteMap, { sites: none, locale: "en" }), "");
});
