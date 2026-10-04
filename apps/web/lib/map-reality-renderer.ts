import { MapboxOverlay } from "@deck.gl/mapbox";
import { Tile3DLayer } from "@deck.gl/geo-layers";
import { Tiles3DLoader } from "@loaders.gl/3d-tiles";
import type { Tileset3D } from "@loaders.gl/tiles";
import type { Map as MapLibreMap } from "maplibre-gl";
import {
  visibleRealityScenes,
  type RealityScene,
  type RealityStatus,
} from "./map-reality";

// Keep the shared WebGL renderer alive across toggles. Recreating it on the
// same MapLibre context can reuse a finalized device and never load a tile.
const overlays = new WeakMap<MapLibreMap, MapboxOverlay>();

/** Loaded only for photo + 3D. Keeps MapLibre's camera and input controls. */
export function attachReality(
  map: MapLibreMap,
  scenes: RealityScene[],
  status: (s: RealityStatus) => void,
  started = performance.now(),
) {
  const requests = new AbortController();
  const tilesets = new Map<string, Tileset3D>();
  const rendered = new Set<string>();
  let disposed = false,
    firstPaint = false,
    tileArrived = false;
  let active: RealityScene[] = [];
  let refineTimer: ReturnType<typeof setTimeout> | undefined;
  let activeKey = "",
    timer: ReturnType<typeof setTimeout> | undefined;
  const beforeId = map.getStyle().layers?.find((l) => l.type === "symbol")?.id;
  const overlayProps = {
    interleaved: true,
    useDevicePixels: Math.min(window.devicePixelRatio, 1.5),
    layers: [],
    onError: () => {
      if (!disposed) status("error");
    },
    onAfterRender: () => {
      if (disposed || !tileArrived || firstPaint) return;
      firstPaint = true;
      refineTimer = setTimeout(() => {
        for (const tileset of tilesets.values()) {
          tileset.options.maximumScreenSpaceError = 8;
          tileset.memoryAdjustedScreenSpaceError = 8;
          void tileset.selectTiles();
        }
      }, 350);
      performance.measure("salikums-reality:first-paint", {
        start: started,
        end: performance.now(),
      });
    },
  };
  const existingOverlay = overlays.get(map);
  const overlay = existingOverlay ?? new MapboxOverlay(overlayProps);
  if (existingOverlay) overlay.setProps(overlayProps);
  else {
    overlays.set(map, overlay);
    map.addControl(overlay);
    map.once("remove", () => {
      overlay.finalize();
      overlays.delete(map);
    });
  }
  map.addSource("reality-credit", {
    type: "geojson",
    data: { type: "FeatureCollection", features: [] },
    attribution:
      '<a href="https://georiga.eu/atvertie-dati/lidar-punktu-makonis/" target="_blank" rel="noopener">© GEO RĪGA</a> · <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a>',
  });
  map.addLayer({
    id: "reality-credit",
    type: "circle",
    source: "reality-credit",
  });

  function update() {
    if (disposed) return;
    const bounds = map.getBounds();
    active = visibleRealityScenes(
      scenes,
      [
        bounds.getWest(),
        bounds.getSouth(),
        bounds.getEast(),
        bounds.getNorth(),
      ],
      map.getZoom(),
    );
    const key = active.map((s) => s.id).join(",");
    if (!active.length) status(map.getZoom() < 14 ? "zoom" : "outside");
    else status(active.some((s) => rendered.has(s.id)) ? "ready" : "loading");
    if (key === activeKey) return;
    activeKey = key;
    for (const id of tilesets.keys())
      if (!active.some((s) => s.id === id)) {
        tilesets.delete(id);
        rendered.delete(id);
      }
    overlay.setProps({
      layers: active.map(
        (scene, index) =>
          new Tile3DLayer({
            id: `reality-${scene.id}`,
            data: scene.tileset,
            loaders: [Tiles3DLoader],
            beforeId,
            pickable: false,
            loadOptions: {
              fetch: (url: string, init?: RequestInit) =>
                fetch(url, { ...init, signal: requests.signal }),
              tileset: {
                maximumScreenSpaceError: firstPaint ? 8 : 24,
                maximumMemoryUsage:
                  active.length === 1
                    ? 256
                    : index === 0
                      ? 128
                      : 128 / (active.length - 1),
                memoryCacheOverflow: 16,
                memoryAdjustedScreenSpaceError: true,
                throttleRequests: true,
                maxRequests: Math.max(2, Math.floor(8 / active.length)),
                debounceTime: 180,
              },
            },
            onTilesetLoad: (tileset) => {
              if (disposed) {
                tileset.destroy();
                return;
              }
              tilesets.set(scene.id, tileset);
            },
            onTileLoad: () => {
              if (disposed) return;
              tileArrived = true;
              rendered.add(scene.id);
              status("ready");
            },
            onTileError: () => {
              if (!disposed && !rendered.size) status("error");
            },
          }),
      ),
    });
  }
  const moving = () => {
    if (timer) clearTimeout(timer);
    // Keep loaded tiles visible while dragging; avoid fetching detail for
    // intermediate camera positions that the user has already left behind.
    for (const tileset of tilesets.values()) tileset.options.loadTiles = false;
  };
  const settled = () => {
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => {
      for (const tileset of tilesets.values()) {
        tileset.options.loadTiles = true;
        void tileset.selectTiles();
      }
      update();
      map.triggerRepaint();
    }, 120);
  };
  map.on("movestart", moving);
  map.on("moveend", settled);
  update();
  return () => {
    disposed = true;
    requests.abort();
    if (timer) clearTimeout(timer);
    if (refineTimer) clearTimeout(refineTimer);
    map.off("movestart", moving);
    map.off("moveend", settled);
    // Empty layers release tile geometry and textures, but retain the shared
    // renderer so turning the view back on does not recreate its WebGL device.
    overlay.setProps({ layers: [], onAfterRender: () => {}, onError: () => {} });
    if (map.getLayer("reality-credit")) map.removeLayer("reality-credit");
    if (map.getSource("reality-credit")) map.removeSource("reality-credit");
    tilesets.clear();
  };
}
