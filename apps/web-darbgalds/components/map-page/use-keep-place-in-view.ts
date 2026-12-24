import { useEffect } from "react";
import type { Map as MapLibreMap } from "maplibre-gl";
import { keepInView } from "@design/map-camera";

/** Keeps the clicked place visible while the object pane opens and takes room from the map. */
export function useKeepPlaceInView(
  map: MapLibreMap | null,
  place: { lng: number; lat: number } | null,
) {
  useEffect(() => {
    if (map && place) return keepInView(map, [place.lng, place.lat]);
  }, [map, place]);
}
