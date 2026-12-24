import type { MapSelection } from "./map-url-state";

/**
 * The key of what the explorer sidebar shows, so each view can keep its own
 * scroll position. Tool panels win over a selection, a selection over a place.
 */
export function sidebarView(
  open: { walk: boolean; layers: boolean; sources: boolean; measure: boolean },
  selection: MapSelection | null,
  place: { lng: number; lat: number } | null,
): string {
  if (open.walk) return "walk";
  if (open.layers) return "layers";
  if (open.sources) return "sources";
  if (open.measure) return "measure";
  if (selection) return `${selection.kind}:${selection.id}`;
  if (place) return `place:${place.lng}:${place.lat}`;
  return "empty";
}

/**
 * Whether a toolbar toggle leaves its tool panel open. A panel hidden behind
 * search results or the time machine comes back to the front instead of closing.
 */
export function panelOpenAfterToggle(
  open: boolean,
  covered: { search: boolean; history: boolean },
): boolean {
  return covered.search || covered.history || !open;
}
