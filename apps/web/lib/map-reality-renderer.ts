import { Tile3DLayer } from "@deck.gl/geo-layers";
import { Tiles3DLoader } from "@loaders.gl/3d-tiles";
import type { Tileset3D } from "@loaders.gl/tiles";
import type { Map as MapLibreMap } from "maplibre-gl";
import { firstLabelLayerId } from "./map-basemap";
import { fetchWithRetry, sharedDeckOverlay } from "./map-deck-overlay";
import {
  MIN_REALITY_ZOOM,
  paddedViewBounds,
  sseForZoom,
  visibleRealityScenes,
  type RealityScene,
  type RealityStatus,
} from "./map-reality";

// Lower is sharper. Far tiles of a tilted camera otherwise settle on blurry
// coarse levels until the camera comes close.
const FINAL_SSE = 6;
const MEMORY_BUDGET_MB = 1536;

/** Loaded only for photo + 3D. Keeps MapLibre's camera and input controls. */
export function attachReality(
  map: MapLibreMap,
  scenes: RealityScene[],
  status: (s: RealityStatus) => void,
  started = performance.now(),
  coverage: (bounds: [number, number, number, number][]) => void = () => {},
) {
  const requests = new AbortController();
  const tilesets = new Map<string, Tileset3D>();
  if (process.env.NODE_ENV === "development")
    (window as unknown as { __realityTilesets?: unknown }).__realityTilesets =
      tilesets;
  const rendered = new Set<string>();
  let disposed = false,
    firstPaint = false,
    tileArrived = false;
  let active: RealityScene[] = [];
  let refineTimer: ReturnType<typeof setTimeout> | undefined;
  let activeKey = "",
    timer: ReturnType<typeof setTimeout> | undefined;
  const beforeId = firstLabelLayerId(map);
  const targetSse = () => sseForZoom(map.getZoom(), FINAL_SSE);
  const applySse = () => {
    const sse = targetSse();
    for (const tileset of tilesets.values()) {
      tileset.options.maximumScreenSpaceError = sse;
      tileset.memoryAdjustedScreenSpaceError = sse;
      void tileset.selectTiles();
    }
  };
  const publishCoverage = () =>
    coverage(scenes.filter((s) => rendered.has(s.id)).map((s) => s.bounds));
  const overlayProps = {
    layers: [],
    onError: () => {
      if (!disposed) status("error");
    },
    onAfterRender: () => {
      if (disposed || !tileArrived || firstPaint) return;
      firstPaint = true;
      refineTimer = setTimeout(() => {
        applySse();
      }, 60);
      performance.measure("salikums-reality:first-paint", {
        start: started,
        end: performance.now(),
      });
    },
  };
  // Kept across toggles; see map-deck-overlay.
  const overlay = sharedDeckOverlay(map);
  overlay.setProps(overlayProps);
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
    active = visibleRealityScenes(scenes, paddedViewBounds(map), map.getZoom());
    const key = active.map((s) => s.id).join(",");
    if (!active.length)
      status(map.getZoom() < MIN_REALITY_ZOOM ? "zoom" : "outside");
    else status(active.some((s) => rendered.has(s.id)) ? "ready" : "loading");
    if (key === activeKey) return;
    activeKey = key;
    for (const id of tilesets.keys())
      if (!active.some((s) => s.id === id)) {
        tilesets.delete(id);
        rendered.delete(id);
      }
    publishCoverage();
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
                fetchWithRetry(url, { ...init, signal: requests.signal }),
              tileset: {
                maximumScreenSpaceError: firstPaint
                  ? targetSse()
                  : Math.max(24, targetSse()),
                // Nearest scene first; a tight budget would raise the error
                // threshold and leave surrounding tiles coarse.
                maximumMemoryUsage: Math.max(
                  192,
                  Math.floor(MEMORY_BUDGET_MB / active.length) *
                    (index === 0 ? 1.5 : 1),
                ),
                memoryCacheOverflow: 128,
                memoryAdjustedScreenSpaceError: true,
                // The scheduler restarts its debounce timer whenever a request
                // finishes, so any non-zero value turns loading into slow waves.
                throttleRequests: true,
                maxRequests: Math.max(8, Math.floor(32 / active.length)),
                debounceTime: 0,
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
              if (!rendered.has(scene.id)) {
                rendered.add(scene.id);
                publishCoverage();
              }
              status("ready");
            },
            onTileError: () => {
              // Cancelled loads also land here; only report an error when
              // nothing has drawn a moment later.
              setTimeout(() => {
                if (!disposed && !rendered.size) status("error");
              }, 2500);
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
      applySse();
      map.triggerRepaint();
    }, 30);
  };
  map.on("movestart", moving);
  map.on("moveend", settled);
  update();
  // An idle map never renders, so deck.gl would not create its layers.
  map.triggerRepaint();
  return () => {
    disposed = true;
    requests.abort();
    if (timer) clearTimeout(timer);
    if (refineTimer) clearTimeout(refineTimer);
    map.off("movestart", moving);
    map.off("moveend", settled);
    // Empty layers release tile geometry and textures, but retain the shared
    // renderer so turning the view back on does not recreate its WebGL device.
    overlay.setProps({
      layers: [],
      onAfterRender: () => {},
      onError: () => {},
    });
    if (map.getLayer("reality-credit")) map.removeLayer("reality-credit");
    if (map.getSource("reality-credit")) map.removeSource("reality-credit");
    tilesets.clear();
    rendered.clear();
    coverage([]);
  };
}
