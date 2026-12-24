import type { Map as MapLibreMap, MapMouseEvent } from "maplibre-gl";

/** Outline the parcel or building under the pointer; returns the cleanup. */
export function trackCadastreHover(map: MapLibreMap) {
  let hovered:
    { layer: "parcels" | "buildings"; id: string | number } | undefined;
  let frame = 0;
  let point: [number, number] | null = null;
  const removeHover = () => {
    if (hovered && map.getSource("cadastre-vector"))
      map.removeFeatureState(
        {
          source: "cadastre-vector",
          sourceLayer: hovered.layer,
          id: hovered.id,
        },
        "parcelHover",
      );
    hovered = undefined;
  };
  const clear = () => {
    cancelAnimationFrame(frame);
    frame = 0;
    point = null;
    removeHover();
    map.getCanvas().style.cursor = "";
  };
  const move = (event: MapMouseEvent) => {
    if (map.isMoving() || map.getZoom() < 13) return clear();
    point = [event.point.x, event.point.y];
    if (frame) return;
    // One hit test per frame, however fast the pointer moves.
    frame = requestAnimationFrame(() => {
      frame = 0;
      if (
        !point ||
        !map.getLayer("cadastre-parcel-hit") ||
        !map.getLayer("cadastre-building-hit")
      )
        return;
      const buildingHit = map.queryRenderedFeatures(point, {
        layers: ["cadastre-building-hit"],
      })[0];
      const parcelHit = buildingHit
        ? undefined
        : map.queryRenderedFeatures(point, {
            layers: ["cadastre-parcel-hit"],
          })[0];
      const id = (buildingHit ?? parcelHit)?.id;
      const layer = buildingHit ? "buildings" : "parcels";
      if (id === hovered?.id && layer === hovered?.layer) return;
      removeHover();
      if (id !== undefined) {
        hovered = { layer, id };
        map.setFeatureState(
          { source: "cadastre-vector", sourceLayer: layer, id },
          { parcelHover: true },
        );
      }
      map.getCanvas().style.cursor = id !== undefined ? "pointer" : "";
    });
  };
  map.on("mousemove", move);
  map.on("movestart", clear);
  map.getCanvas().addEventListener("mouseleave", clear);
  return () => {
    clear();
    map.off("mousemove", move);
    map.off("movestart", clear);
    map.getCanvas().removeEventListener("mouseleave", clear);
  };
}
