"use client";
/** The Context Catalog: the overview, one dataset's page, or the detailed catalogue tree, chosen by the address. */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CatalogueBrowser, type CatalogueBrowserProps } from "./catalogue-browser";
import { CatalogueDataset } from "./catalogue-dataset";
import { CatalogueHome } from "./catalogue-home";
import { catalogueMode, type CatalogueMode } from "./catalogue-summary";
import { createCatalogueClient } from "./catalogue-service";
import { EdnaCompare } from "./edna-compare-page";
import { CtdStation, CtdStations } from "./ctd-pages";
import type { MyDataClient } from "./my-data";
import { EdnaSite, EdnaSites, EdnaTaxa, EdnaTaxon } from "./edna-pages";
import { usePageFocus, usePageTitle } from "./page-hooks";

/** What stays the same while only a choice within the page changes. */
export const pageOf = (mode: CatalogueMode) => [mode.kind, "id" in mode ? mode.id : "name" in mode ? mode.name : "of" in mode ? mode.of : ""].join(":");

export function ContextCatalog(props: CatalogueBrowserProps & { onAsk?: (question: string) => void; mine?: MyDataClient }) {
  const client = useMemo(() => props.client ?? createCatalogueClient(), [props.client]);
  const [mode, setMode] = useState<CatalogueMode | null>(null);
  const anchor = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const read = () => setMode(catalogueMode(window.location.search));
    read(); window.addEventListener("popstate", read); return () => window.removeEventListener("popstate", read);
  }, []);
  const go = useCallback((url: string) => {
    window.history.pushState(null, "", url); setMode(catalogueMode(new URL(url, window.location.href).search));
    // The page scrolls inside the application shell, not the window: start the new page at its top.
    for (let node = anchor.current?.parentElement; node; node = node.parentElement) {
      if (node.scrollTop > 0) { node.scrollTop = 0; break; }
    }
    window.scrollTo?.(0, 0);
  }, []);
  /** A choice within one page: a new address, but the page stays where it is. */
  const stay = useCallback((url: string) => { window.history.pushState(null, "", url); setMode(catalogueMode(new URL(url, window.location.href).search)); }, []);
  usePageFocus(mode && pageOf(mode));
  usePageTitle(anchor, props.locale === "en" ? "Context Catalog" : "コンテキストカタログ", mode !== null);
  if (mode === null) return null;
  const { onAsk: _onAsk, mine, ...browserProps } = props;
  return <div ref={anchor} style={{ display: "contents" }}>{mode.kind === "home" ? <CatalogueHome client={client} mine={mine} locale={props.locale} go={go} />
    : mode.kind === "dataset" ? <CatalogueDataset key={mode.id} client={client} locale={props.locale} id={mode.id} snapshotId={mode.snapshotId} go={go} />
    : mode.kind === "ctd-stations" ? <CtdStations client={client} mine={mine} locale={props.locale} go={go} />
    : mode.kind === "ctd-station" ? <CtdStation key={mode.id} client={client} mine={mine} locale={props.locale} go={go} stay={stay} id={mode.id} cast={mode.cast} measure={mode.measure} beside={mode.beside} besideCast={mode.besideCast} />
    : mode.kind === "sites" ? <EdnaSites client={client} mine={mine} locale={props.locale} go={go} />
    : mode.kind === "site" ? <EdnaSite key={mode.id} client={client} mine={mine} locale={props.locale} go={go} id={mode.id} onAsk={props.onAsk} />
    : mode.kind === "taxa" ? <EdnaTaxa client={client} locale={props.locale} go={go} />
    : mode.kind === "taxon" ? <EdnaTaxon key={mode.name} client={client} mine={mine} locale={props.locale} go={go} name={mode.name} onAsk={props.onAsk} />
    : mode.kind === "compare" ? <EdnaCompare key={mode.of} client={client} mine={mine} locale={props.locale} go={go} of={mode.of} a={mode.a} b={mode.b} />
    : <CatalogueBrowser {...browserProps} client={client} onOverview={() => go("/?view=catalogue")} />}</div>;
}
