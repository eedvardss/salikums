import { Tile3DLayer } from "@deck.gl/geo-layers";
import { Tiles3DLoader } from "@loaders.gl/3d-tiles";
import type { Tileset3D } from "@loaders.gl/tiles";
import type { Map as MapLibreMap } from "maplibre-gl";
import { firstLabelLayerId } from "./map-basemap";
import { fetchWithRetry, sharedDeckOverlay } from "./map-deck-overlay";
import { GEORIGA_ATTRIBUTION } from "./map-georiga-3d";

const LAYER_ID = "georiga-lod2";
const CREDIT = "georiga-lod2-credit";

/**
 * deck.gl skips, while picking, every tile whose centre projects more than a
 * quarter screen from the pointer. A 250 m building tile is far wider than
 * that at street zoom, so clicks near its edges would miss: pick them all
 * (a few dozen tiles at most).
 */
class BuildingTilesLayer extends Tile3DLayer {
  static layerName = "BuildingTilesLayer";
  filterSubLayer(params: Parameters<Tile3DLayer["filterSubLayer"]>[0]) {
    return super.filterSubLayer({ ...params, cullRect: undefined });
  }
}

export type Lod2Renderer = {
  /** Ground position of the building surface under a screen point, if any. */
  pick(x: number, y: number): [number, number] | null;
  dispose(): void;
};

/**
 * Loaded only when the LOD2 model is chosen. The prepared tileset has two
 * levels: 1 km overview blocks (simple prisms) and 250 m tiles with roofs.
 */
export function attachLod2(
  map: MapLibreMap,
  tileset: string,
  onTile: () => void,
  onError: () => void,
): Lod2Renderer {
  const requests = new AbortController();
  let disposed = false;
  let loaded: Tileset3D | null = null;
  let drawn = false;
  const overlay = sharedDeckOverlay(map);
  if (process.env.NODE_ENV === "development")
    (window as unknown as { __lod2Tileset?: () => unknown }).__lod2Tileset =
      () => loaded;
  map.addSource(CREDIT, {
    type: "geojson",
    data: { type: "FeatureCollection", features: [] },
    attribution: GEORIGA_ATTRIBUTION,
  });
  map.addLayer({ id: CREDIT, type: "circle", source: CREDIT });
  overlay.setProps({
    onError: () => {},
    onAfterRender: () => {},
    layers: [
      new BuildingTilesLayer({
        // Interleaved with MapLibre: drawn below the basemap labels.
        ...{ beforeId: firstLabelLayerId(map) },
        id: LAYER_ID,
        data: tileset,
        loaders: [Tiles3DLoader],
        pickable: true,
        loadOptions: {
          fetch: (url: string, init?: RequestInit) =>
            fetchWithRetry(url, { ...init, signal: requests.signal }),
          tileset: {
            maximumScreenSpaceError: 16,
            maximumMemoryUsage: 768,
            memoryCacheOverflow: 128,
            memoryAdjustedScreenSpaceError: true,
            throttleRequests: true,
            maxRequests: 12,
            debounceTime: 0,
          },
        },
        onTilesetLoad: (value: Tileset3D) => {
          if (disposed) value.destroy();
          else loaded = value;
        },
        onTileLoad: () => {
          if (disposed) return;
          drawn = true;
          onTile();
        },
        onTileError: () => {
          // Cancelled loads land here too; report only when nothing is drawn.
          setTimeout(() => {
            if (!disposed && !drawn) onError();
          }, 2500);
        },
      }),
    ],
  });
  // An idle map never renders, so deck.gl would not create its layers.
  map.triggerRepaint();
  return {
    pick(x, y) {
      if (disposed) return null;
      const info = overlay.pickObject({
        x,
        y,
        radius: 3,
        layerIds: [LAYER_ID],
        unproject3D: true,
      });
      const coordinate = info?.coordinate;
      return coordinate && Number.isFinite(coordinate[0])
        ? [coordinate[0], coordinate[1]]
        : null;
    },
    dispose() {
      disposed = true;
      requests.abort();
      overlay.setProps({ layers: [] });
      if (map.getLayer(CREDIT)) map.removeLayer(CREDIT);
      if (map.getSource(CREDIT)) map.removeSource(CREDIT);
      loaded = null;
    },
  };
}
