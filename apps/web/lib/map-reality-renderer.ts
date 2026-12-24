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
const FIRST_PAINT_SSE = 24;
const MEMORY_BUDGET_MB = 1536;
const CREDIT = "reality-credit";

/** An empty layer whose source puts the attribution on the map. */
function installCredit(map: MapLibreMap) {
  map.addSource(CREDIT, {
    type: "geojson",
    data: { type: "FeatureCollection", features: [] },
    attribution:
      '<a href="https://georiga.eu/atvertie-dati/lidar-punktu-makonis/" target="_blank" rel="noopener">© GEO RĪGA</a> · <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a>',
  });
  map.addLayer({
    id: CREDIT,
    type: "circle",
    source: CREDIT,
  });
}

function removeCredit(map: MapLibreMap) {
  if (map.getLayer(CREDIT)) map.removeLayer(CREDIT);
  if (map.getSource(CREDIT)) map.removeSource(CREDIT);
}

/** The memory and request budget of one scene among those in view. */
const tilesetOptions = (
  screenSpaceError: number,
  sceneCount: number,
  nearest: boolean,
) => ({
  maximumScreenSpaceError: screenSpaceError,
  // Nearest scene first; a tight budget would raise the error
  // threshold and leave surrounding tiles coarse.
  maximumMemoryUsage: Math.max(
    192,
    Math.floor(MEMORY_BUDGET_MB / sceneCount) * (nearest ? 1.5 : 1),
  ),
  memoryCacheOverflow: 128,
  memoryAdjustedScreenSpaceError: true,
  // The scheduler restarts its debounce timer whenever a request
  // finishes, so any non-zero value turns loading into slow waves.
  throttleRequests: true,
  maxRequests: Math.max(8, Math.floor(32 / sceneCount)),
  debounceTime: 0,
});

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
  /** Scenes with at least one tile drawn. */
  const rendered = new Set<string>();
  let disposed = false;
  let firstPaint = false;
  let tileArrived = false;
  let activeKey = "";
  let refineTimer: ReturnType<typeof setTimeout> | undefined;
  let settleTimer: ReturnType<typeof setTimeout> | undefined;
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
  // Kept across toggles; see map-deck-overlay.
  const overlay = sharedDeckOverlay(map);
  overlay.setProps({
    layers: [],
    onError: () => {
      if (!disposed) status("error");
    },
    onAfterRender: () => {
      if (disposed || !tileArrived || firstPaint) return;
      firstPaint = true;
      refineTimer = setTimeout(applySse, 60);
      performance.measure("salikums-reality:first-paint", {
        start: started,
        end: performance.now(),
      });
    },
  });
  installCredit(map);

  function update() {
    if (disposed) return;
    const active = visibleRealityScenes(
      scenes,
      paddedViewBounds(map),
      map.getZoom(),
    );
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
              tileset: tilesetOptions(
                firstPaint
                  ? targetSse()
                  : Math.max(FIRST_PAINT_SSE, targetSse()),
                active.length,
                index === 0,
              ),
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
    if (settleTimer) clearTimeout(settleTimer);
    // Keep loaded tiles visible while dragging; avoid fetching detail for
    // intermediate camera positions that the user has already left behind.
    for (const tileset of tilesets.values()) tileset.options.loadTiles = false;
  };
  const settled = () => {
    if (settleTimer) clearTimeout(settleTimer);
    settleTimer = setTimeout(() => {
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
    if (settleTimer) clearTimeout(settleTimer);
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
    removeCredit(map);
    tilesets.clear();
    rendered.clear();
    coverage([]);
  };
}
