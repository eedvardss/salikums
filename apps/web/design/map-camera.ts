import type { Map as MapLibreMap } from "maplibre-gl";
import { easeDuration } from "@shared/lib/map-ease";
import { fitWalkRoute, type Position } from "@shared/lib/map-walk";

/** How far below the map's centre a point must sit to clear a panel lying over the map. */
function panelOffset(map: MapLibreMap) {
  const canvas = map.getContainer().getBoundingClientRect();
  const page = map.getContainer().closest<HTMLElement>(".map-page");
  const command = page?.querySelector<HTMLElement>(".map-command-panel");
  const panelOverMap =
    command && command.getBoundingClientRect().right > canvas.left + 8;
  if (!panelOverMap) return 0;
  // CSS min()/percentage max-height stays unresolved in getComputedStyle.
  // Match the compact sidebar cap so selected pins remain below its surface.
  const compactPanelHeight = Math.min(
    window.innerHeight * 0.7,
    (page?.clientHeight ?? canvas.height) - 60,
  );
  return Math.max(0, Math.min(compactPanelHeight / 2, canvas.height / 2 - 70));
}

/**
 * Flies to the searched address. The sidebar never resizes the map, so there
 * is nothing to follow afterwards and the returned function does nothing.
 */
export function goToAddress(
  map: MapLibreMap,
  center: [number, number],
  zoom: number,
) {
  map.easeTo({
    center,
    zoom,
    duration: easeDuration(700),
    offset: [0, panelOffset(map)],
  });
  return () => {};
}

/** Shows a whole route; on a phone it stays below the panel covering the top. */
export function showWalkRoute(map: MapLibreMap, route: Position[]) {
  if (!window.matchMedia("(max-width: 800px)").matches)
    return fitWalkRoute(map, route);
  fitWalkRoute(map, route, {
    top: Math.min(320, map.getContainer().clientHeight / 2),
    bottom: 48,
    left: 24,
    right: 24,
  });
}
