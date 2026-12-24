import type { Map as MapLibreMap, MapLibreEvent } from "maplibre-gl";
import { easeDuration } from "@shared/lib/map-ease";

export { fitWalkRoute as showWalkRoute } from "@shared/lib/map-walk";

/** Room a pin needs around its point: its own height above, the map's buttons on the right. */
const MARGIN = { top: 64, right: 64, bottom: 40, left: 32 };

/**
 * Keeps a picked point visible while the details pane opens beside or below
 * the map and takes room from it. Ends when the user moves the map.
 */
export function keepInView(map: MapLibreMap, point: [number, number]) {
  const check = () => {
    // A camera move under way is let finish before looking where it ended.
    if (map.isMoving()) return void map.once("moveend", check);
    const { clientWidth: width, clientHeight: height } = map.getContainer();
    const { x, y } = map.project(point);
    const visible =
      x >= MARGIN.left &&
      x <= width - MARGIN.right &&
      y >= MARGIN.top &&
      y <= height - MARGIN.bottom;
    if (!visible) map.easeTo({ center: point, duration: easeDuration(300) });
  };
  const stop = () => {
    map.off("resize", check);
    map.off("moveend", check);
    map.off("movestart", onMove);
  };
  const onMove = (event: MapLibreEvent) => {
    if (event.originalEvent) stop();
  };
  map.on("resize", check);
  map.on("movestart", onMove);
  return stop;
}

/** Flies to the searched address; the returned function stops following it. */
export function goToAddress(
  map: MapLibreMap,
  center: [number, number],
  zoom: number,
) {
  const stop = keepInView(map, center);
  map.easeTo({ center, zoom, duration: easeDuration(700) });
  return stop;
}
