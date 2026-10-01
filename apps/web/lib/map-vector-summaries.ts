import type { Map as MapLibreMap, VectorTileSource } from "maplibre-gl";
import { vectorLayers, type VectorLayer } from "./map-vector-overlays";

export const SUMMARY_KINDS = [
  "notableTrees",
  "pollutionHistorical",
  "natureMonuments",
  "degradedBuildings",
  "buildings",
] as const;
export type VectorSummaryLayer = VectorLayer & {
  displayMaxzoom: number;
  replaceNativePointsBelow: number | null;
};
const colors: Record<string, string> = {
  notableTrees: "#2a734f",
  pollutionHistorical: "#b42318",
  natureMonuments: "#3e7d51",
  degradedBuildings: "#ac2323",
  buildings: "#526e68",
};
export const summaryLayerId = (kind: string) => `${kind}-vector-summary`;
const sourceId = (kind: string) => `summary-vector-${kind}`;

export function summaryLayers(raw: unknown): VectorSummaryLayer[] {
  const entries = (
    raw as { layers?: Record<string, Record<string, unknown>> } | null
  )?.layers;
  return vectorLayers(raw, SUMMARY_KINDS).flatMap((layer) => {
    const item = entries?.[layer.id];
    const displayMaxzoom = item?.displayMaxzoom;
    const replaceNativePointsBelow = item?.replaceNativePointsBelow ?? null;
    if (
      !Number.isInteger(displayMaxzoom) ||
      Number(displayMaxzoom) <= layer.minzoom ||
      Number(displayMaxzoom) > layer.maxzoom + 1 ||
      (replaceNativePointsBelow !== null &&
        (!Number.isInteger(replaceNativePointsBelow) ||
          Number(replaceNativePointsBelow) < layer.minzoom ||
          Number(replaceNativePointsBelow) > Number(displayMaxzoom)))
    )
      return [];
    return [
      {
        ...layer,
        displayMaxzoom: Number(displayMaxzoom),
        replaceNativePointsBelow:
          replaceNativePointsBelow === null
            ? null
            : Number(replaceNativePointsBelow),
      },
    ];
  });
}

/** Independent summaries keep warm tiles on toggle; invisible sources request no tiles. */
export function installVectorSummaries(
  map: MapLibreMap,
  layers: VectorSummaryLayer[],
  active: Partial<Record<string, boolean>>,
  retry = false,
  onFailure?: (kind: string, error: unknown) => void,
): string[] {
  const installed: string[] = [];
  const remove = (kind: string) => {
    if (map.getLayer(summaryLayerId(kind)))
      map.removeLayer(summaryLayerId(kind));
    if (map.getSource(sourceId(kind))) map.removeSource(sourceId(kind));
  };
  const desired = new Set(layers.map((layer) => layer.id));
  for (const kind of SUMMARY_KINDS) if (!desired.has(kind)) remove(kind);
  for (const layer of layers) {
    if (!active[layer.id] && !map.getSource(sourceId(layer.id))) continue;
    const source = sourceId(layer.id),
      id = summaryLayerId(layer.id);
    try {
      const config = {
        type: "vector" as const,
        tiles: layer.tiles,
        minzoom: layer.minzoom,
        maxzoom: layer.maxzoom,
        bounds: layer.bounds,
        attribution: layer.attribution,
      };
      let existing = map.getSource(source) as VectorTileSource | undefined;
      if (existing) {
        const previous = existing.serialize();
        if (
          JSON.stringify([
            previous.bounds,
            previous.minzoom,
            previous.maxzoom,
            previous.attribution,
          ]) !==
          JSON.stringify([
            config.bounds,
            config.minzoom,
            config.maxzoom,
            config.attribution,
          ])
        ) {
          remove(layer.id);
          existing = undefined;
        } else if (
          retry ||
          JSON.stringify(previous.tiles) !== JSON.stringify(config.tiles)
        )
          existing.setTiles(config.tiles);
      }
      if (!existing) map.addSource(source, config);
      if (!map.getSource(source))
        throw new Error(`Summary source ${source} was not installed`);
      const previous = map.getLayer(id);
      if (previous && previous.sourceLayer !== layer.sourceLayer)
        map.removeLayer(id);
      if (!map.getLayer(id))
        map.addLayer({
          id,
          type: "circle",
          source,
          "source-layer": layer.sourceLayer,
          minzoom: layer.minzoom,
          maxzoom: layer.displayMaxzoom,
          layout: { visibility: active[layer.id] ? "visible" : "none" },
          paint: {
            "circle-color": colors[layer.id] ?? "#52695f",
            "circle-radius": [
              "interpolate",
              ["linear"],
              ["coalesce", ["get", "point_count"], 1],
              1,
              1.7,
              10,
              2.4,
              100,
              3.2,
              1000,
              4,
            ],
            "circle-opacity": 0.86,
            "circle-stroke-color": "#fff",
            "circle-stroke-width": 0.45,
          },
        });
      if (!map.getLayer(id))
        throw new Error(`Summary style ${id} was not installed`);
      map.setLayerZoomRange(id, layer.minzoom, layer.displayMaxzoom);
      map.setLayoutProperty(
        id,
        "visibility",
        active[layer.id] ? "visible" : "none",
      );
      installed.push(layer.id);
    } catch (error) {
      remove(layer.id);
      onFailure?.(layer.id, error);
    }
  }
  return installed;
}
