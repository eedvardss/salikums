"use client";
import { useEffect, useState } from "react";
import type { Map as MapLibreMap } from "maplibre-gl";
import {
  visibleRealityScenes,
  type RealityScene,
  type RealityStatus,
} from "@/lib/map-reality";

export function useMapReality(map: MapLibreMap | null, enabled: boolean) {
  const [status, setStatus] = useState<RealityStatus>("off");
  useEffect(() => {
    if (!map || !enabled) {
      setStatus("off");
      return;
    }
    const controller = new AbortController();
    let dispose: (() => void) | undefined;
    let scenes: RealityScene[] | undefined;
    let pending = false;
    async function start() {
      if (dispose || pending || controller.signal.aborted) return;
      if (map!.getZoom() < 14) {
        setStatus("zoom");
        return;
      }
      pending = true;
      const started = performance.now();
      setStatus("loading");
      try {
        scenes ??= await fetch("/api/v1/map/reality/catalog", {
          signal: controller.signal,
          cache: "no-cache",
        }).then((r) => {
          if (!r.ok) throw new Error("3D catalog unavailable");
          return r.json();
        });
        if (controller.signal.aborted) return;
        const b = map!.getBounds();
        if (
          !visibleRealityScenes(
            scenes!,
            [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()],
            map!.getZoom(),
          ).length
        ) {
          setStatus(map!.getZoom() < 14 ? "zoom" : "outside");
          return;
        }
        const module = await import("@/lib/map-reality-renderer");
        if (!controller.signal.aborted)
          dispose = module.attachReality(map!, scenes!, setStatus, started);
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
  return status;
}
