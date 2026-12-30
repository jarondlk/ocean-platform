"use client";
/** A real map (GSI pale tiles via Leaflet) of where catalogue data was collected. */
import { useEffect, useRef, useState } from "react";
import type { Family } from "./catalogue-summary";
import type { Locale } from "./model";
import "leaflet/dist/leaflet.css";

export type MapSite = { lat: number; lon: number; count: number; label: string; key?: string; own?: boolean };
export type MapArea = { south: number; north: number; west: number; east: number; label: string; family: Family };
export type MapPlace = { lat: number; lon: number; label: string; family: Family; key?: string; own?: boolean };
export type MapLayers = { sites: MapSite[]; areas: MapArea[]; places: MapPlace[] };

const TILES = "https://cyberjapandata.gsi.go.jp/xyz/pale/{z}/{x}/{y}.png";
const ATTRIBUTION = '<a href="https://maps.gsi.go.jp/development/ichiran.html" target="_blank" rel="noopener noreferrer">地理院タイル</a>';
const FAMILY_CLASS: Record<Family, string> = { edna_metabarcoding: "edna", remote_sensing: "sst", ctd: "ctd", metagenome: "metagenome" };
// Japan, for the moment before data bounds are known.
// A person's own sites outside this area stay on the map but, beside any inside it, don't set its first view, which would show neither place.
const AROUND_JAPAN: [[number, number], [number, number]] = [[20, 118], [50, 158]];
const JAPAN: [[number, number], [number, number]] = [[30, 128], [45.5, 146]];

export const aroundJapan = (place: { lat: number; lon: number }): boolean =>
  place.lat >= AROUND_JAPAN[0][0] && place.lat <= AROUND_JAPAN[1][0] && place.lon >= AROUND_JAPAN[0][1] && place.lon <= AROUND_JAPAN[1][1];

/** The mark an arrow, Home or End key leads to; null for any other key. Marks are in order from north to south. */
export function markAfter(key: string, at: number, count: number): number | null {
  if (key === "ArrowRight" || key === "ArrowDown") return Math.min(at + 1, count - 1);
  if (key === "ArrowLeft" || key === "ArrowUp") return Math.max(at - 1, 0);
  return key === "Home" ? 0 : key === "End" ? count - 1 : null;
}

function escape(text: string): string {
  return text.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]!));
}

export function CatalogueMap({ layers, locale, label, onPick, height = 360 }: { layers: MapLayers; locale: Locale; label: string; onPick?: (key: string) => void; height?: number }) {
  const host = useRef<HTMLDivElement>(null);
  const pick = useRef(onPick); pick.current = onPick;
  const signature = JSON.stringify(layers);
  const [keyboard, setKeyboard] = useState(false);
  const ja = locale === "ja";
  const hint = onPick ? (ja ? "矢印キー：次の印へ、Enter：選択" : "Arrow keys: next mark. Enter: select") : (ja ? "矢印キー：次の印へ" : "Arrow keys: next mark");
  useEffect(() => {
    let disposed = false;
    let map: import("leaflet").Map | null = null;
    void import("leaflet").then((module) => {
      const L = (module as any).default ?? module;
      if (disposed || !host.current) return;
      map = L.map(host.current, { scrollWheelZoom: false, minZoom: 5, maxZoom: 15, attributionControl: true });
      map!.attributionControl.setPrefix('<a href="https://leafletjs.com" target="_blank" rel="noopener noreferrer">Leaflet</a>');
      L.tileLayer(TILES, { attribution: ATTRIBUTION, minZoom: 5, maxNativeZoom: 18, maxZoom: 18, crossOrigin: false, referrerPolicy: "no-referrer" }).addTo(map);
      const bounds = L.latLngBounds([]), marks: { mark: any; lat: number; lon: number; label: string; key?: string }[] = [];
      for (const area of layers.areas) {
        const box = L.rectangle([[area.south, area.west], [area.north, area.east]], { className: `cmap-area cmap-${FAMILY_CLASS[area.family]}`, weight: 1.5 });
        box.bindTooltip(escape(area.label), { sticky: true }).addTo(map); bounds.extend(box.getBounds());
        const { lat, lng } = box.getBounds().getCenter(); marks.push({ mark: box, lat, lon: lng, label: area.label });
      }
      const near = [...layers.sites, ...layers.places].some(aroundJapan);
      const inView = (place: MapSite | MapPlace) => !place.own || !near || aroundJapan(place);
      const ring = (place: MapPlace) => {
        // Own rings are wider than the largest circle and lie below, so a site of OCEAN's at the same place stays visible and can be picked.
        const mark = L.circleMarker([place.lat, place.lon], { className: `cmap-place cmap-${place.own ? "own" : FAMILY_CLASS[place.family]}`, radius: place.own ? 13 : 9, weight: 2, dashArray: "3 3" });
        if (place.key) mark.on("click", () => pick.current?.(place.key!));
        mark.bindTooltip(escape(place.label)).addTo(map); marks.push({ mark, ...place });
        if (inView(place)) bounds.extend(mark.getLatLng());
      };
      layers.places.filter((p) => p.own).forEach(ring);
      const largest = Math.max(1, ...layers.sites.map((s) => s.count));
      for (const site of layers.sites) {
        const dot = L.circleMarker([site.lat, site.lon], { className: `cmap-site cmap-${site.own ? "own" : "edna"}`, radius: 3 + 7 * Math.sqrt(site.count / largest), weight: 1 });
        dot.bindTooltip(escape(site.label));
        if (site.key) dot.on("click", () => pick.current?.(site.key!));
        dot.addTo(map); marks.push({ mark: dot, ...site }); if (inView(site)) bounds.extend(dot.getLatLng());
      }
      layers.places.filter((p) => !p.own).forEach(ring);
      if (bounds.isValid()) map!.fitBounds(bounds, { padding: [24, 24], maxZoom: 11 });
      else map!.fitBounds(JAPAN);
      // For the keyboard all marks are one tab stop: arrow keys go from mark to mark, and Leaflet shows the label of the focused one.
      marks.sort((a, b) => b.lat - a.lat || a.lon - b.lon);
      const paths: SVGElement[] = marks.map((m) => m.mark.getElement());
      paths.forEach((path, at) => {
        const { mark, lat, lon, label: name, key } = marks[at], choose = key && pick.current ? () => pick.current?.(key) : null;
        path.setAttribute("role", choose ? "button" : "img");
        path.setAttribute("aria-label", name);
        path.setAttribute("tabindex", at ? "-1" : "0");
        path.addEventListener("focus", () => {
          path.removeAttribute("aria-describedby"); // the label is the name already
          if (!path.matches(":focus-visible")) return; // a mouse click
          setKeyboard(true);
          map!.panInside([lat, lon], { paddingTopLeft: [30, 56], paddingBottomRight: [30, 30], animate: false }); // below the hint
        });
        path.addEventListener("blur", () => setKeyboard(false));
        path.addEventListener("keydown", (event) => {
          if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
          const next = markAfter(event.key, at, marks.length);
          if (event.key === "Escape") mark.closeTooltip();
          else if (choose && (event.key === "Enter" || event.key === " ")) { event.preventDefault(); choose(); }
          else if (next !== null) {
            event.preventDefault();
            path.setAttribute("tabindex", "-1"); paths[next].setAttribute("tabindex", "0");
            paths[next].focus({ preventScroll: true });
          }
        });
      });
      const drawing = paths[0]?.closest("svg");
      drawing?.setAttribute("role", "group");
      drawing?.setAttribute("aria-label", ja ? `地図上の印：${marks.length}件。${hint}` : `${marks.length} marks on the map. ${hint}`);
    });
    return () => { disposed = true; map?.remove(); };
    // Layers are compared by value so a re-render with equal data keeps the map as it is.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [signature, locale]);
  return <div className="cmap" style={{ height }}><div ref={host} className="cmap-canvas" role="region" aria-label={label} />
    {keyboard && <span aria-hidden="true" style={{ position: "absolute", top: 10, right: 10, maxWidth: "70%", padding: "4px 8px", fontSize: 11, color: "var(--text)", background: "var(--surface)", border: "1px solid var(--line)" }}>{hint}</span>}</div>;
}
