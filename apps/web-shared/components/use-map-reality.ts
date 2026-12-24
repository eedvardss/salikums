"use client";
import { useEffect, useState } from "react";
import type { Map as MapLibreMap } from "maplibre-gl";
import {
  loadRealityCatalog,
  paddedViewBounds,
  MIN_REALITY_ZOOM,
  visibleRealityScenes,
  type RealityScene,
  type RealityStatus,
} from "@shared/lib/map-reality";

type Bounds = [number, number, number, number];

export function useMapReality(map: MapLibreMap | null, enabled: boolean) {
  const [status, setStatus] = useState<RealityStatus>("off");
  const [covered, setCovered] = useState<Bounds[]>([]);
  useEffect(() => {
    if (!map || !enabled) {
      setStatus("off");
      setCovered([]);
      return;
    }
    const controller = new AbortController();
    let dispose: (() => void) | undefined;
    let scenes: RealityScene[] | undefined;
    let pending = false;
    async function start() {
      if (dispose || pending || controller.signal.aborted) return;
      if (map!.getZoom() < MIN_REALITY_ZOOM) {
        setStatus("zoom");
        return;
      }
      pending = true;
      const started = performance.now();
      setStatus("loading");
      try {
        scenes ??= await loadRealityCatalog();
        if (controller.signal.aborted) return;
        if (
          !visibleRealityScenes(scenes!, paddedViewBounds(map!), map!.getZoom())
            .length
        ) {
          setStatus(map!.getZoom() < MIN_REALITY_ZOOM ? "zoom" : "outside");
          return;
        }
        const module = await import("@shared/lib/map-reality-renderer");
        if (!controller.signal.aborted)
          dispose = module.attachReality(
            map!,
            scenes!,
            setStatus,
            started,
            setCovered,
          );
      } catch {
        if (!controller.signal.aborted) setStatus("error");
      } finally {
        pending = false;
      }
    }
    void start();
    map.on("moveend", start);
    return () => {
      controller.abort();
      map.off("moveend", start);
      dispose?.();
    };
  }, [map, enabled]);
  return { status, covered };
}
