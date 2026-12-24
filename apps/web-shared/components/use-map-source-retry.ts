"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import type { Map as MapLibreMap } from "maplibre-gl";
import { createMapRetry } from "@shared/lib/map-retry";

const MANIFEST_TIMEOUT_MS = 5000;

export async function fetchManifest(url: string, signal: AbortSignal) {
  const response = await fetch(url, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(MANIFEST_TIMEOUT_MS)]),
  });
  if (!response.ok) throw new Error("Map source unavailable");
  return response.json();
}

/**
 * A revision that advances after a coalesced retry: on failures the hook
 * schedules, on map errors from its own sources, and when the browser is online.
 */
export function useSourceRetry(
  map: MapLibreMap | null,
  ownsSource: (sourceId: string) => boolean,
  interval?: number,
) {
  const [revision, setRevision] = useState(0);
  const schedule = useRef(() => {});
  const owns = useRef(ownsSource);
  useEffect(() => {
    if (!map) return;
    const retry = createMapRetry(
      () => setRevision((value) => value + 1),
      interval,
    );
    const failed = (event: object) => {
      const { sourceId } = event as { sourceId?: string };
      if (sourceId && owns.current(sourceId)) retry.schedule();
    };
    schedule.current = retry.schedule;
    map.on("error", failed);
    window.addEventListener("online", retry.schedule);
    return () => {
      retry.dispose();
      schedule.current = () => {};
      map.off("error", failed);
      window.removeEventListener("online", retry.schedule);
    };
  }, [map, interval]);
  return [revision, useCallback(() => schedule.current(), [])] as const;
}
