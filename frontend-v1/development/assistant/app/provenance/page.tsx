"use client";
/** Local provenance card check against assistant/dev_server.py's source register. */
import { useMemo, useState } from "react";
import { createCatalogueClient } from "../../../../src/catalogue-service";
import { ProvenanceCard } from "../../../../src/provenance-card";
import type { Locale } from "../../../../src/model";
import "../../../../src/catalogue-browser.css";

const cases = [["edna_metabarcoding", "2022EarthWatch"], ["edna_metabarcoding", undefined], ["ctd", undefined], ["metagenome", undefined], ["remote_sensing", undefined],
  ["record", "ctd-stations"], ["record", "mur-sst-erddap"], ["record", "anemone"]] as const;

export default function ProvenanceDevelopmentPage() {
  const [locale, setLocale] = useState<Locale>("en");
  const [pick, setPick] = useState(0);
  const client = useMemo(() => createCatalogueClient(), []);
  const [family, project] = cases[pick];
  return <div style={{ maxWidth: 520, margin: "0 auto", padding: 16, background: "var(--canvas)", minHeight: "100vh" }}>
    <aside style={{ fontSize: 12, display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 12 }}>
      {cases.map(([f, p], i) => <button key={i} aria-pressed={i === pick} onClick={() => setPick(i)}>{f}{p ? ` · ${p}` : ""}</button>)}
      <button onClick={() => setLocale(locale === "en" ? "ja" : "en")}>{locale === "en" ? "日本語" : "English"}</button>
    </aside>
    <div className="cb-inspector-content" style={{ background: "var(--surface)", border: "1px solid var(--line)" }}>
      {family === "record" ? <ProvenanceCard client={client} entryId={project} locale={locale} />
        : <ProvenanceCard client={client} node={{ source_family: family }} projectId={project} locale={locale} technical={<p>(technical details)</p>} />}
    </div>
  </div>;
}
