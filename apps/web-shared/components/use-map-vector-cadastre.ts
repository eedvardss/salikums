"use client";
import { useEffect, useRef, useState } from "react";
import type { Map as MapLibreMap, VectorTileSource } from "maplibre-gl";
import { fetchManifest, useSourceRetry } from "./use-map-source-retry";
import { trackCadastreHover } from "@shared/lib/map-cadastre-hover";
import {
  installVectorCadastre,
  showCadastre,
} from "@shared/lib/map-cadastre-layers";

/** Official vector cadastre with hover outlines, or the raster fallback. */
export function useVectorCadastre(
  map: MapLibreMap | null,
  visible: { parcels: boolean; buildings: boolean },
  hover: boolean,
) {
  const [vector, setVector] = useState(false);
  const [checked, setChecked] = useState(false);
  const [revision, retry] = useSourceRetry(
    map,
    (id) => id === "cadastre-vector",
  );
  const latestVisible = useRef(visible);
  latestVisible.current = visible;

  useEffect(() => {
    if (!map) return;
    const abort = new AbortController();
    const useRaster = () => {
      if (!abort.signal.aborted) setVector(false);
    };
    fetchManifest("/api/v1/map/cadastre/vector/manifest", abort.signal)
      .then((manifest) => {
        if (abort.signal.aborted) return;
        if (!manifest?.complete || !manifest.tiles?.length) return useRaster();
        const existing = map.getSource<VectorTileSource>("cadastre-vector");
        if (existing) existing.setTiles(manifest.tiles);
        else installVectorCadastre(map, manifest, latestVisible.current);
        setVector(true);
      })
      .catch(() => {
        useRaster();
        if (!abort.signal.aborted) retry();
      })
      .finally(() => {
        if (!abort.signal.aborted) setChecked(true);
      });
    return () => abort.abort();
  }, [map, revision, retry]);

  useEffect(() => {
    if (map) showCadastre(map, visible, vector, checked);
  }, [map, visible.parcels, visible.buildings, vector, checked]);

  useEffect(() => {
    if (map && vector && hover) return trackCadastreHover(map);
  }, [map, vector, hover]);

  return { vector, checked };
}
