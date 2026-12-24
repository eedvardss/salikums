import type { Map as MapLibreMap } from "maplibre-gl";
import {
  HISTORY_RESOLUTIONS,
  historyTileAt,
  historyTileCorners,
  historyTileSpan,
  toLks,
} from "./map-history.ts";
import type { HistoricMap } from "./map-history-catalog.ts";

const MAX_VISIBLE_TILES = 32;

type TileRange = {
  level: number;
  left: number;
  right: number;
  top: number;
  bottom: number;
};

const tileCount = (range: TileRange) =>
  (range.right - range.left + 1) * (range.bottom - range.top + 1);

/** Ground size of one device pixel at the current zoom, metres. */
function metresPerDevicePixel(map: MapLibreMap) {
  const metresPerPixel =
    (156543.03392 * Math.cos((map.getCenter().lat * Math.PI) / 180)) /
    2 ** map.getZoom();
  return metresPerPixel / Math.min(window.devicePixelRatio || 1, 2);
}

/** The LKS-92 tiles that cover the view at the sharpest affordable level. */
function visibleTileRange(map: MapLibreMap, maxLevel: number): TileRange {
  const bounds = map.getBounds();
  const corners = [
    bounds.getNorthWest(),
    bounds.getNorthEast(),
    bounds.getSouthWest(),
    bounds.getSouthEast(),
  ].map((corner) => toLks(corner.lng, corner.lat));
  const xs = corners.map(([x]) => x);
  const ys = corners.map(([, y]) => y);
  const rangeAt = (level: number): TileRange => {
    const span = historyTileSpan(level);
    const [left, top] = historyTileAt(Math.min(...xs), Math.max(...ys), span);
    const [right, bottom] = historyTileAt(
      Math.max(...xs),
      Math.min(...ys),
      span,
    );
    return { level, left, right, top, bottom };
  };

  const targetResolution = metresPerDevicePixel(map);
  let level = 0;
  while (level < maxLevel && HISTORY_RESOLUTIONS[level] > targetResolution)
    level++;
  let range = rangeAt(level);
  while (tileCount(range) > MAX_VISIBLE_TILES && level > 0) {
    level--;
    range = rangeAt(level);
  }
  return range;
}

function addTile(
  map: MapLibreMap,
  id: string,
  selection: HistoricMap,
  level: number,
  row: number,
  column: number,
) {
  map.addSource(id, {
    type: "image",
    url: `/api/map-history/imagery/${selection.id}/${level}/${row}/${column}`,
    coordinates: historyTileCorners(level, row, column),
  });
  map.addLayer({
    id,
    source: id,
    type: "raster",
    paint: { "raster-fade-duration": 0 },
  });
}

/**
 * MapLibre cannot tile the LĢIA cache's LKS-92 grid, so every visible tile is its
 * own image source. Returns the function that matches those sources to the view.
 */
export function createNativeTileUpdater(
  map: MapLibreMap,
  selection: HistoricMap,
  isDisposed: () => boolean,
  onTileRemoved: (id: string) => void,
) {
  let shown = new Set<string>();
  return () => {
    if (isDisposed() || !map.isStyleLoaded()) return;
    const range = visibleTileRange(map, selection.maxLevel ?? 9);
    const needed = new Set<string>();
    for (let row = range.top; row <= range.bottom; row++)
      for (let column = range.left; column <= range.right; column++) {
        const id = `tile-${range.level}-${row}-${column}`;
        needed.add(id);
        if (!shown.has(id))
          addTile(map, id, selection, range.level, row, column);
      }
    // Keep the previous resolution visible until its replacement is
    // ready. Otherwise every zoom briefly exposes the coverage hatch.
    if (![...needed].every((id) => map.isSourceLoaded(id))) {
      shown = new Set([...shown, ...needed]);
      return;
    }
    for (const id of shown)
      if (!needed.has(id)) {
        map.removeLayer(id);
        map.removeSource(id);
        onTileRemoved(id);
      }
    shown = needed;
  };
}
