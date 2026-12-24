"use client";
import { useEffect, useState, type RefObject } from "react";
import type { Map as MapLibreMap } from "maplibre-gl";
import { mapUrlQuery, type MapUrlState } from "@shared/lib/map-url-state";

type Recorded = Omit<MapUrlState, "camera" | "hasCamera"> & {
  walk: { origin: [number, number] | null } | null;
};

/**
 * Keeps the map page's URL in step with every state it records; the camera is
 * saved by calling the returned `save` on moveend. Each save also reports the
 * zoom to `onZoom`.
 */
export function useMapUrlSync(
  mapRef: RefObject<MapLibreMap | null>,
  ready: boolean,
  recorded: Recorded,
  onZoom: (zoom: number) => void,
) {
  // The page the map opened on: teardown can save after the router has moved on.
  const [path] = useState(() => window.location.pathname);
  function save() {
    const m = mapRef.current;
    // Initial resize and teardown can emit moveend before restored state is ready.
    if (!m || !ready) return;
    onZoom(m.getZoom());
    const params = mapUrlQuery(
      {
        camera: {
          center: m.getCenter().toArray(),
          zoom: m.getZoom(),
          bearing: m.getBearing(),
          pitch: m.getPitch(),
        },
        ...recorded,
      },
      new URLSearchParams(window.location.search),
    );
    const url = `${path}?${params}`;
    if (window.location.pathname + window.location.search !== url)
      window.history.replaceState(null, "", url);
  }

  // The 15-minute view writes its own URL parameters, so it is not a trigger.
  const { selection, photo, parcels, buildings, buildings3d } = recorded;
  const { buildingModel, overlays } = recorded;
  useEffect(() => {
    if (ready) save();
  }, [
    ready,
    selection,
    photo,
    parcels,
    buildings,
    buildings3d,
    buildingModel,
    overlays,
  ]);

  return save;
}
