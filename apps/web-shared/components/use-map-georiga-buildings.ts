"use client";
import { useEffect, useState } from "react";
import type {
  FillExtrusionLayerSpecification,
  Map as MapLibreMap,
  MapMouseEvent,
} from "maplibre-gl";
import {
  createBuildingPopup,
  failedPopupBody,
  lod1PopupBody,
  lod2PopupBody,
} from "./map-building-model-popup";
import { firstLabelLayerId } from "@shared/lib/map-basemap";
import type { Lod2Renderer } from "@shared/lib/map-buildings-renderer";
import {
  buildingsStatus,
  GEORIGA_ATTRIBUTION,
  LOD1_MIN_ZOOM,
  LOD1_PAINT,
  LOD2_MIN_ZOOM,
  loadGeoriga3d,
  type BuildingModel,
  type Buildings3dStatus,
  type Georiga3dManifest,
  type Lod2Building,
} from "@shared/lib/map-georiga-3d";
import { paddedViewBounds } from "@shared/lib/map-reality";

type Bounds = [number, number, number, number];
type GeorigaModel = Exclude<BuildingModel, "auto">;
const LOD1_SOURCE = "georiga-lod1";
const LOD1_LAYER = "georiga-lod1";

function installLod1(map: MapLibreMap, manifest: Georiga3dManifest["lod1"]) {
  map.addSource(LOD1_SOURCE, {
    type: "vector",
    tiles: manifest.tiles!,
    minzoom: 13,
    maxzoom: manifest.maxzoom ?? 16,
    bounds: manifest.bounds,
    attribution: GEORIGA_ATTRIBUTION,
  });
  map.addLayer(
    {
      id: LOD1_LAYER,
      type: "fill-extrusion",
      source: LOD1_SOURCE,
      "source-layer": manifest.sourceLayer ?? "georigaLod1",
      minzoom: LOD1_MIN_ZOOM,
      paint: LOD1_PAINT as FillExtrusionLayerSpecification["paint"],
    },
    firstLabelLayerId(map),
  );
}

function removeLod1(map: MapLibreMap) {
  if (map.getLayer(LOD1_LAYER)) map.removeLayer(LOD1_LAYER);
  if (map.getSource(LOD1_SOURCE)) map.removeSource(LOD1_SOURCE);
}

/** The LOD2 building at a point; null where the model has none. */
async function fetchLod2Building(
  [lng, lat]: [number, number],
  signal: AbortSignal,
) {
  const response = await fetch(
    `/api/v1/map/georiga-3d/lod2/building?lng=${lng.toFixed(7)}&lat=${lat.toFixed(7)}`,
    { signal },
  );
  if (response.status === 404) return null;
  if (!response.ok) throw new Error("building lookup failed");
  return (await response.json()) as Lod2Building;
}

/** Draws one GEO RĪGA model and answers clicks on its buildings; returns the cleanup. */
function attachGeorigaModel(
  map: MapLibreMap,
  model: GeorigaModel,
  setStatus: (status: Buildings3dStatus) => void,
  setCoverage: (coverage: Bounds[]) => void,
) {
  let disposed = false;
  let manifest: Georiga3dManifest | null = null;
  let renderer: Lod2Renderer | null = null;
  let drawn = false;
  let failed = false;
  let lookup: AbortController | null = null;
  const popup = createBuildingPopup(map);
  const minZoom = model === "lod2" ? LOD2_MIN_ZOOM : LOD1_MIN_ZOOM;

  function refresh() {
    if (disposed) return;
    if (failed) return setStatus("error");
    const next = buildingsStatus(
      manifest?.[model],
      paddedViewBounds(map),
      map.getZoom(),
      minZoom,
    );
    setStatus(
      next === "ready" && model === "lod2" && !drawn ? "loading" : next,
    );
  }

  /** Bring the generic buildings back. */
  function fail() {
    failed = true;
    setCoverage([]);
  }

  async function attachLod2(tileset: string) {
    try {
      const module = await import("@shared/lib/map-buildings-renderer");
      if (disposed) return;
      renderer = module.attachLod2(
        map,
        tileset,
        () => {
          if (!drawn) {
            drawn = true;
            refresh();
          }
        },
        () => {
          fail();
          refresh();
        },
      );
    } catch {
      fail();
    }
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
    const { available, coverage, bounds } = manifest[model];
    if (!available) {
      setStatus("missing");
      return;
    }
    setCoverage(coverage?.length ? coverage : [bounds!]);
    if (model === "lod1") installLod1(map, manifest.lod1);
    else await attachLod2(manifest.lod2.tileset!);
    refresh();
  }

  async function clickLod2(event: MapMouseEvent) {
    const at = renderer?.pick(event.point.x, event.point.y);
    if (!at) return;
    lookup?.abort();
    const request = (lookup = new AbortController());
    try {
      const building = await fetchLod2Building(at, request.signal);
      if (building && !disposed) popup.show(lod2PopupBody(building), at);
    } catch {
      if (request.signal.aborted || disposed) return;
      popup.show(failedPopupBody(), at);
    }
  }

  function clickLod1(event: MapMouseEvent) {
    const feature = map.queryRenderedFeatures(event.point, {
      layers: [LOD1_LAYER],
    })[0];
    if (!feature) return;
    popup.show(
      lod1PopupBody(feature.properties ?? {}, manifest?.lod1.sourceModified),
      [event.lngLat.lng, event.lngLat.lat],
    );
  }

  const click = (event: MapMouseEvent) => {
    if (model === "lod2") void clickLod2(event);
    else if (map.getLayer(LOD1_LAYER)) clickLod1(event);
  };

  void start();
  map.on("moveend", refresh);
  map.on("click", click);
  return () => {
    disposed = true;
    lookup?.abort();
    popup.remove();
    map.off("moveend", refresh);
    map.off("click", click);
    renderer?.dispose();
    removeLod1(map);
  };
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
    return attachGeorigaModel(map, model, setStatus, setCoverage);
  }, [map, model]);
  return { status, coverage };
}
