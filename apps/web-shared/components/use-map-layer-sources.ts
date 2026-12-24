"use client";
import { useEffect, useRef } from "react";
import type { Map as MapLibreMap, RasterTileSource } from "maplibre-gl";
import { useMapGeorigaBuildings } from "./use-map-georiga-buildings";
import type { useMapInstance } from "./use-map-instance";
import type { useMapLayerSettings } from "./use-map-layer-settings";
import { useMapPreload } from "./use-map-preload";
import { useMapReality } from "./use-map-reality";
import { usePointLayers } from "./use-map-point-layers";
import { useVectorCadastre } from "./use-map-vector-cadastre";
import { useVectorOverlays } from "./use-map-vector-overlays";
import { MAP_LAYERS } from "@shared/lib/map-catalog";
import { RELIEF_KIND } from "@shared/lib/map-georiga-3d";
import type { LayerData } from "@shared/lib/map-layer-data";

/** Swap the internet speed tiles between all speeds and slow-only focus. */
function useInternetSpeedFocus(map: MapLibreMap | null, slow: boolean) {
  const applied = useRef(false);
  useEffect(() => {
    if (!map || applied.current === slow) return;
    const source = map.getSource<RasterTileSource>("internetCoverage");
    if (!source) return;
    source.setTiles([
      `${MAP_LAYERS.internetCoverage.tileUrl}${slow ? "&slow=true" : ""}`,
    ]);
    applied.current = slow;
  }, [map, slow]);
}

/** Loads and shows everything the layer settings switch on. */
export function useMapLayerSources(
  map: MapLibreMap | null,
  settings: ReturnType<typeof useMapLayerSettings>,
  {
    cadastreHover,
    viewRevision,
    readiness,
  }: {
    cadastreHover: boolean;
    /** Advances after every camera move. */
    viewRevision: number;
    readiness: ReturnType<typeof useMapInstance>["readiness"];
  },
) {
  const { photo, parcels, buildings, buildings3d, buildingModel, overlays } =
    settings;
  const reality = useMapReality(
    map,
    photo && buildings3d && buildingModel === "auto",
  );
  const georiga = useMapGeorigaBuildings(
    map,
    buildings3d ? buildingModel : "auto",
  );
  const cadastre = useVectorCadastre(
    map,
    { parcels, buildings },
    cadastreHover,
  );
  const vector = useVectorOverlays(map, overlays);
  useInternetSpeedFocus(map, !!overlays.internetSlowOnly);
  const points = usePointLayers(
    map,
    overlays,
    vector.installed,
    viewRevision,
    readiness,
  );
  useMapPreload(map, {
    overlays,
    vectorOverlays: vector.installed,
    parcels,
    buildings,
    photo,
    viewRevision,
  });
  return { reality, georiga, cadastre, vector, points };
}

/** What the sidebar panels show about the loaded layers. */
export function layerDataOf(
  { points, vector }: ReturnType<typeof useMapLayerSources>,
  reliefMissing: boolean,
): LayerData {
  return {
    ...points,
    status: reliefMissing
      ? {
          ...points.status,
          [RELIEF_KIND]: "Reljefa modelis šajā serverī vēl nav sagatavots.",
        }
      : points.status,
    vectorOverlays: vector.installed,
    vectorMetadata: vector.metadata,
    vectorChecked: vector.checked,
  };
}
