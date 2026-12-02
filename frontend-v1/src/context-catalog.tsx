"use client";
/** The Context Catalog: the overview, one dataset's page, or the detailed catalogue tree, chosen by the address. */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CatalogueBrowser, type CatalogueBrowserProps } from "./catalogue-browser";
import { CatalogueDataset } from "./catalogue-dataset";
import { CatalogueHome } from "./catalogue-home";
import { catalogueMode, type CatalogueMode } from "./catalogue-summary";
import { createCatalogueClient } from "./catalogue-service";

export function ContextCatalog(props: CatalogueBrowserProps) {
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
  if (mode === null) return null;
  return <div ref={anchor} style={{ display: "contents" }}>{mode.kind === "home" ? <CatalogueHome client={client} locale={props.locale} go={go} />
    : mode.kind === "dataset" ? <CatalogueDataset key={mode.id} client={client} locale={props.locale} id={mode.id} snapshotId={mode.snapshotId} go={go} />
    : <CatalogueBrowser {...props} client={client} onOverview={() => go("/?view=catalogue")} />}</div>;
}
