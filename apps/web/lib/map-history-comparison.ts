import type {
  Map as MapLibreMap,
  RasterSourceSpecification,
} from "maplibre-gl";
import {
  ARCHIVE_TILE_VERSION,
  type HistoricMap,
} from "./map-history-catalog.ts";
import { createNativeTileUpdater } from "./map-history-native-tiles.ts";
import { photoMapSource } from "./map-imagery.ts";
import { createTileRetry, recreateSource } from "./map-retry.ts";

export type HistoryCamera = { center: [number, number]; zoom: number };

export const LOADING_MAPS = "Ielādē kartes…";

const PAPER_STYLE = {
  version: 8 as const,
  sources: {},
  layers: [
    {
      id: "paper",
      type: "background" as const,
      paint: { "background-color": "#e7e9e1" },
    },
  ],
};

type ComparisonEvents = {
  onCameraMove: (camera: HistoryCamera) => void;
  onCenterChange: (center: [number, number]) => void;
  onReady: () => void;
  onStatus: (status: string) => void;
  onError: (error: string) => void;
};

type ComparisonOptions = ComparisonEvents & {
  olderHost: HTMLElement;
  newerHost: HTMLElement;
  /** Both maps follow the size of this element. */
  frame: HTMLElement | null;
  older: HistoricMap;
  newer: HistoricMap;
  camera: HistoryCamera;
  minZoom: number;
};

/** Moving either map moves the other one to the same view. */
function synchronizeCameras(
  older: MapLibreMap,
  newer: MapLibreMap,
  onCameraMove: (camera: HistoryCamera) => void,
) {
  let synchronizing = false;
  const follow = (source: MapLibreMap, target: MapLibreMap) => {
    if (synchronizing) return;
    synchronizing = true;
    target.jumpTo({
      center: source.getCenter(),
      zoom: source.getZoom(),
      bearing: 0,
      pitch: 0,
    });
    onCameraMove({
      center: source.getCenter().toArray(),
      zoom: source.getZoom(),
    });
    synchronizing = false;
  };
  older.on("move", () => follow(older, newer));
  newer.on("move", () => follow(newer, older));
}

/**
 * An archive's transparent scan edges are missing coverage, not
 * missing requests. Distinguish them from an unloaded blank tile.
 */
function hatchCoverageGaps(map: MapLibreMap) {
  const size = 16;
  const data = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++)
    for (let x = 0; x < size; x++) {
      const stripe = (x + y) % size < 2;
      data.set(
        stripe ? [207, 212, 203, 255] : [234, 237, 229, 255],
        (y * size + x) * 4,
      );
    }
  map.addImage("coverage-gap", { width: size, height: size, data });
  map.setPaintProperty("paper", "background-pattern", "coverage-gap");
}

const archiveSource = (selection: HistoricMap): RasterSourceSpecification => ({
  type: "raster",
  tiles: [
    `/api/map-history/archive/${selection.id}/{z}/{x}/{y}?v=${ARCHIVE_TILE_VERSION}`,
  ],
  tileSize: 512,
  minzoom: 5,
  // Beyond the scan's own detail MapLibre overzooms.
  maxzoom: selection.maxZoom ?? 17,
  bounds: selection.bounds,
});

function addTiledImagery(map: MapLibreMap, selection: HistoricMap) {
  map.addSource(
    "imagery",
    selection.type === "photo" ? photoMapSource() : archiveSource(selection),
  );
  map.addLayer({
    id: "imagery",
    source: "imagery",
    type: "raster",
    paint: { "raster-fade-duration": 0 },
  });
}

/** Two synchronized maps of the same view, each showing one historic map. */
export function createHistoryComparison(
  lib: typeof import("maplibre-gl"),
  options: ComparisonOptions,
) {
  const { onCenterChange, onReady, onStatus, onError } = options;
  let disposed = false;
  const mapOptions = {
    style: PAPER_STYLE,
    center: options.camera.center,
    zoom: options.camera.zoom,
    minZoom: options.minZoom,
    maxZoom: 18,

    attributionControl: false as const,
    dragRotate: false,
    pitchWithRotate: false,
    touchPitch: false,
    renderWorldCopies: false,
  };
  const older = new lib.Map({ container: options.olderHost, ...mapOptions });
  const newer = new lib.Map({ container: options.newerHost, ...mapOptions });
  synchronizeCameras(older, newer, options.onCameraMove);
  older.on("moveend", () => {
    if (!disposed) onCenterChange(older.getCenter().toArray());
  });

  const tileRetries: ReturnType<typeof createTileRetry>[] = [];
  /** Sources with an unrecovered tile failure, one set per map. */
  const failedSources: Set<string>[] = [];

  function showHistoricMap(map: MapLibreMap, selection: HistoricMap) {
    const failed = new Set<string>();
    failedSources.push(failed);
    const tileRetry = createTileRetry((id) => {
      if (disposed || !map.getSource(id)) return;
      failed.delete(id);
      recreateSource(map, id);
    });
    tileRetries.push(tileRetry);

    map.on("load", () => {
      if (selection.type !== "photo") hatchCoverageGaps(map);
      if (selection.type === "native") {
        const updateTiles = createNativeTileUpdater(
          map,
          selection,
          () => disposed,
          (id) => failed.delete(id),
        );
        updateTiles();
        map.on("moveend", updateTiles);
        map.on("idle", updateTiles);
      } else addTiledImagery(map, selection);
      if (!disposed) onReady();
    });
    map.on("dataloading", () => {
      if (!disposed) onStatus(LOADING_MAPS);
    });
    map.on("idle", () => {
      if (disposed || !older.loaded() || !newer.loaded()) return;
      onStatus("");
      if (failedSources.every((sources) => !sources.size)) onError("");
      for (const id of Object.keys(map.getStyle().sources)) {
        if (!failed.has(id)) tileRetry.succeeded(id);
      }
    });
    map.on("error", (event) => {
      const id = (event as { sourceId?: string }).sourceId;
      if (id && map.getSource(id)) {
        failed.add(id);
        tileRetry.report(id);
      }
      if (!disposed) {
        onStatus("");
        onError(
          `${selection.date} · ${selection.name}: attēla fragments nav pieejams.`,
        );
      }
    });
  }
  showHistoricMap(older, options.older);
  showHistoricMap(newer, options.newer);
  newer.addControl(new lib.ScaleControl({ unit: "metric" }), "bottom-right");

  const resize = new ResizeObserver(() => {
    older.resize();
    newer.resize();
  });
  if (options.frame) resize.observe(options.frame);

  return {
    older,
    dispose() {
      disposed = true;
      resize.disconnect();
      tileRetries.forEach((tileRetry) => tileRetry.dispose());
      older.remove();
      newer.remove();
    },
  };
}
