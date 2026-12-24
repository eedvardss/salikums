"use client";
import { useEffect, useRef, useState } from "react";
import type { Map as MapLibreMap } from "maplibre-gl";
import {
  cityCoverageTarget,
  coversPoint,
  isLocalMap,
  type HistoricMap,
} from "@shared/lib/map-history-catalog";
import {
  createHistoryComparison,
  LOADING_MAPS,
  type HistoryCamera,
} from "@shared/lib/map-history-comparison";

/** Owns the two synchronized maps of the time machine and their shared camera. */
export function useMapHistoryComparison(
  initialCamera: HistoryCamera,
  leftMap: HistoricMap,
  rightMap: HistoricMap,
) {
  const frame = useRef<HTMLDivElement>(null);
  const olderHost = useRef<HTMLDivElement>(null);
  const newerHost = useRef<HTMLDivElement>(null);
  /** Moving this map moves both. */
  const leadMap = useRef<MapLibreMap | null>(null);
  const camera = useRef(initialCamera);
  const [center, setCenter] = useState<[number, number]>(camera.current.center);
  const [status, setStatus] = useState(LOADING_MAPS);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let disposed = false;
    let cleanup = () => {};
    setReady(false);
    setError("");
    setStatus(LOADING_MAPS);
    void import("maplibre-gl")
      .then((lib) => {
        if (disposed || !olderHost.current || !newerHost.current) return;
        lib.setWorkerUrl("/map-worker/maplibre-gl-worker.mjs");
        const comparison = createHistoryComparison(lib, {
          olderHost: olderHost.current,
          newerHost: newerHost.current,
          frame: frame.current,
          older: leftMap,
          newer: rightMap,
          camera: camera.current,
          minZoom: Math.min(6, initialCamera.zoom),
          onCameraMove: (moved) => {
            camera.current = moved;
          },
          onCenterChange: setCenter,
          onReady: () => setReady(true),
          onStatus: setStatus,
          onError: setError,
        });
        leadMap.current = comparison.older;
        cleanup = () => {
          comparison.dispose();
          leadMap.current = null;
        };
      })
      .catch(() => {
        if (!disposed) setError("Karti neizdevās ielādēt. Mēģini vēlreiz.");
      });
    return () => {
      disposed = true;
      cleanup();
    };
  }, [leftMap.id, rightMap.id, attempt]);

  useEffect(() => {
    camera.current = initialCamera;
    setCenter(initialCamera.center);
    leadMap.current?.jumpTo(initialCamera);
  }, [initialCamera]);

  /** Move the view to where the newly chosen map has something to show. */
  function showCoverage(chosen: HistoricMap) {
    const map = leadMap.current;
    if (map) {
      if (chosen.id === "cities") {
        map.jumpTo({
          center: cityCoverageTarget(camera.current.center),
          zoom: Math.max(12.5, camera.current.zoom),
        });
      } else if (
        !coversPoint(chosen, camera.current.center) ||
        (isLocalMap(chosen) && camera.current.zoom < 11)
      ) {
        const [west, south, east, north] = chosen.bounds;
        const fit = map.cameraForBounds(
          [
            [west, south],
            [east, north],
          ],
          { padding: 45, maxZoom: 14 },
        );
        if (fit) map.jumpTo(fit);
      }
      // Save the target before source changes recreate the two synchronized maps.
      camera.current = {
        center: map.getCenter().toArray(),
        zoom: map.getZoom(),
      };
      setCenter(camera.current.center);
    }
    setError("");
  }

  return {
    frame,
    olderHost,
    newerHost,
    center,
    status,
    error,
    ready,
    showCoverage,
    retry: () => setAttempt((previous) => previous + 1),
    zoomIn: () => leadMap.current?.zoomIn(),
    zoomOut: () => leadMap.current?.zoomOut(),
  };
}
