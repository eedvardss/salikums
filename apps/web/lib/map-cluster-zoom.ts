import type { MapGeoJSONFeature } from "maplibre-gl";

/** Below this distance from the maximum zoom a cluster can no longer split. */
const MAX_ZOOM_MARGIN = 0.05;

/**
 * Where a click on a cluster dot takes the camera: onto the dot, at least one
 * level closer and at least as far as the zoom where the cluster splits.
 * Null when there is no cluster or the map is already zoomed in fully.
 */
export function clusterZoomTarget(
  cluster:
    Pick<MapGeoJSONFeature, "geometry" | "properties"> | null | undefined,
  zoom: number,
  maxZoom: number,
): { center: [number, number]; zoom: number } | null {
  if (!cluster || zoom >= maxZoom - MAX_ZOOM_MARGIN) return null;
  const expansionZoom =
    Number(cluster.properties.expansionZoom) || Math.floor(zoom) + 2;
  return {
    center: (cluster.geometry as GeoJSON.Point).coordinates as [number, number],
    zoom: Math.min(maxZoom, Math.max(zoom + 1, expansionZoom)),
  };
}
