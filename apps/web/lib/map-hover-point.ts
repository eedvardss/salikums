/**
 * A point the sidebar asks the map to mark while a row is hovered or focused (a nearby
 * sale, for example). One window event keeps the panels free of the map instance.
 */
export type HoverPoint = { lng: number; lat: number } | null;

const EVENT = "salikums:map-hover-point";

export function showHoverPoint(point: HoverPoint) {
  window.dispatchEvent(new CustomEvent<HoverPoint>(EVENT, { detail: point }));
}

export function onHoverPoint(listener: (point: HoverPoint) => void) {
  const handle = (event: Event) =>
    listener((event as CustomEvent<HoverPoint>).detail);
  window.addEventListener(EVENT, handle);
  return () => window.removeEventListener(EVENT, handle);
}

/** "Koraļļu iela 9, Katlakalns, Ķekavas pag., Ķekavas nov., LV-2111" → "Koraļļu iela 9, Katlakalns". */
export function shortAddress(address: string) {
  const parts = address
    .split(", ")
    .filter((part) => !/^LV-\d{4}$/.test(part) && !/ (pag|nov)\.$/.test(part));
  return parts.join(", ") || address;
}
