"use client";
import { useEffect, useState } from "react";
import * as maplibregl from "maplibre-gl";
import type { Map as MapLibreMap, MapMouseEvent } from "maplibre-gl";
import styles from "./map-buildings-3d.module.css";
import { firstLabelLayerId } from "@/lib/map-basemap";
import { date } from "@/lib/format";
import {
  buildingsStatus,
  GEORIGA_ATTRIBUTION,
  GEORIGA_PAGES,
  LOD1_MIN_ZOOM,
  LOD1_PAINT,
  LOD2_MIN_ZOOM,
  loadGeoriga3d,
  lod1Facts,
  lod2Facts,
  type BuildingModel,
  type Buildings3dStatus,
  type Fact,
  type Georiga3dManifest,
  type Lod2Building,
} from "@/lib/map-georiga-3d";
import { paddedViewBounds } from "@/lib/map-reality";

type Bounds = [number, number, number, number];
const LOD1_SOURCE = "georiga-lod1";
const LOD1_LAYER = "georiga-lod1";

function popupBody(
  heading: string,
  title: string,
  facts: Fact[],
  note: string,
  url: string,
) {
  const body = document.createElement("div");
  body.className = styles.popup;
  const kicker = document.createElement("span");
  kicker.textContent = heading;
  const strong = document.createElement("strong");
  strong.textContent = title;
  const list = document.createElement("dl");
  for (const fact of facts) {
    const term = document.createElement("dt");
    term.textContent = fact.label;
    const value = document.createElement("dd");
    value.textContent = fact.value;
    list.append(term, value);
  }
  const small = document.createElement("small");
  small.append(`${note} `);
  const link = document.createElement("a");
  link.href = url;
  link.target = "_blank";
  link.rel = "noreferrer";
  link.textContent = "Avots ↗";
  small.append(link);
  body.append(kicker, strong, list, small);
  return body;
}

/**
 * GEO RĪGA building models as an alternative to the generic extrusions (and to
 * the photo model): LOD2 roofs through deck.gl, LOD1 blocks through MapLibre.
 * Returns the view status and the areas where the generic buildings must hide.
 */
export function useMapGeorigaBuildings(
  map: MapLibreMap | null,
  model: BuildingModel,
) {
  const [status, setStatus] = useState<Buildings3dStatus>("off");
  const [coverage, setCoverage] = useState<Bounds[]>([]);
  useEffect(() => {
    if (!map || model === "auto") {
      setStatus("off");
      setCoverage([]);
      return;
    }
    const m = map;
    const kind: "lod2" | "lod1" = model;
    let disposed = false;
    let manifest: Georiga3dManifest | null = null;
    let drawn = false;
    let failed = false;
    let renderer: import("@/lib/map-buildings-renderer").Lod2Renderer | null =
      null;
    let popup: maplibregl.Popup | null = null;
    let lookup: AbortController | null = null;
    const part = () => (manifest ? manifest[kind] : undefined);
    const minZoom = model === "lod2" ? LOD2_MIN_ZOOM : LOD1_MIN_ZOOM;

    function refresh() {
      if (disposed) return;
      if (failed) return setStatus("error");
      const next = buildingsStatus(
        part(),
        paddedViewBounds(m),
        m.getZoom(),
        minZoom,
      );
      setStatus(
        next === "ready" && model === "lod2" && !drawn ? "loading" : next,
      );
    }

    function show(element: HTMLElement, at: [number, number]) {
      popup?.remove();
      popup = new maplibregl.Popup({ maxWidth: "300px" })
        .setLngLat(at)
        .setDOMContent(element)
        .addTo(m);
    }

    async function clickLod2(event: MapMouseEvent) {
      const at = renderer?.pick(event.point.x, event.point.y);
      if (!at) return;
      lookup?.abort();
      const request = (lookup = new AbortController());
      try {
        const response = await fetch(
          `/api/v1/map/georiga-3d/lod2/building?lng=${at[0].toFixed(7)}&lat=${at[1].toFixed(7)}`,
          { signal: request.signal },
        );
        if (response.status === 404 || disposed) return;
        if (!response.ok) throw new Error("building lookup failed");
        const building = (await response.json()) as Lod2Building;
        const modified = building.source?.modified;
        const rows = lod2Facts(building);
        show(
          popupBody(
            "Ēkas augstums · GEO RĪGA LOD2",
            rows.find((fact) => fact.label === "Augstums")?.value ?? "—",
            rows.filter((fact) => fact.label !== "Augstums"),
            `Aprēķināts no modeļa ģeometrijas (2021./2022. g. aerolāzerskenēšana)${modified ? `, datne ${date(modified)}` : "."}`,
            GEORIGA_PAGES.lod2,
          ),
          at,
        );
      } catch {
        if (request.signal.aborted || disposed) return;
        const failedBody = document.createElement("div");
        failedBody.className = styles.popup;
        failedBody.textContent = "Ēkas datus neizdevās ielādēt.";
        show(failedBody, at);
      }
    }

    function clickLod1(event: MapMouseEvent) {
      const feature = m.queryRenderedFeatures(event.point, {
        layers: [LOD1_LAYER],
      })[0];
      if (!feature) return;
      const rows = lod1Facts(feature.properties ?? {});
      const modified = manifest?.lod1.sourceModified;
      show(
        popupBody(
          "Ēkas augstums · GEO RĪGA LOD1",
          rows.find((fact) => fact.label === "Augstums")?.value ?? "—",
          rows.filter((fact) => fact.label !== "Augstums"),
          `Bloku modelis no LĢIA 2021. g. aerolāzerskenēšanas${modified ? `, datne ${date(modified)}` : "."}`,
          GEORIGA_PAGES.lod1,
        ),
        [event.lngLat.lng, event.lngLat.lat],
      );
    }

    const click = (event: MapMouseEvent) => {
      if (model === "lod2") void clickLod2(event);
      else if (m.getLayer(LOD1_LAYER)) clickLod1(event);
    };

    function installLod1(part: Georiga3dManifest["lod1"]) {
      m.addSource(LOD1_SOURCE, {
        type: "vector",
        tiles: part.tiles!,
        minzoom: 13,
        maxzoom: part.maxzoom ?? 16,
        bounds: part.bounds,
        attribution: GEORIGA_ATTRIBUTION,
      });
      m.addLayer(
        {
          id: LOD1_LAYER,
          type: "fill-extrusion",
          source: LOD1_SOURCE,
          "source-layer": part.sourceLayer ?? "georigaLod1",
          minzoom: LOD1_MIN_ZOOM,
          paint:
            LOD1_PAINT as maplibregl.FillExtrusionLayerSpecification["paint"],
        },
        firstLabelLayerId(m),
      );
    }

    async function start() {
      setStatus("loading");
      try {
        manifest = await loadGeoriga3d();
      } catch {
        if (!disposed) setStatus("error");
        return;
      }
      if (disposed) return;
      const chosen = manifest[kind];
      if (!chosen.available) {
        setStatus("missing");
        return;
      }
      setCoverage(chosen.coverage?.length ? chosen.coverage : [chosen.bounds!]);
      if (model === "lod1") installLod1(manifest.lod1);
      else {
        try {
          const module = await import("@/lib/map-buildings-renderer");
          if (disposed) return;
          renderer = module.attachLod2(
            m,
            manifest.lod2.tileset!,
            () => {
              if (!drawn) {
                drawn = true;
                refresh();
              }
            },
            () => {
              failed = true;
              setCoverage([]);
              refresh();
            },
          );
        } catch {
          failed = true;
          setCoverage([]);
        }
      }
      refresh();
    }

    void start();
    m.on("moveend", refresh);
    m.on("click", click);
    return () => {
      disposed = true;
      lookup?.abort();
      popup?.remove();
      m.off("moveend", refresh);
      m.off("click", click);
      renderer?.dispose();
      if (m.getLayer(LOD1_LAYER)) m.removeLayer(LOD1_LAYER);
      if (m.getSource(LOD1_SOURCE)) m.removeSource(LOD1_SOURCE);
    };
  }, [map, model]);
  return { status, coverage };
}
