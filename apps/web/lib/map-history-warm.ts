import {
  ARCHIVE_TILE_VERSION,
  HISTORIC_MAPS,
  archiveMaxZoom,
  isLocalMap,
  type HistoricMap,
  type MapBounds,
} from "./map-history-catalog.ts";
import { historyTileAt, historyTileSpan, toLks } from "./map-history.ts";

export { archiveMaxZoom, isLocalMap };

/** Tile requests the time machine makes, for prefilling the local store. */
export type WarmTile = { map: string; path: string };

const ARCHIVE_MIN_ZOOM = 5;
const ARCHIVE_MAX_ZOOM = 17;

export function lonLatTile(lon: number, lat: number, z: number) {
  const n = 2 ** z,
    rad = (lat * Math.PI) / 180;
  return [
    Math.min(n - 1, Math.max(0, Math.floor(((lon + 180) / 360) * n))),
    Math.min(
      n - 1,
      Math.max(
        0,
        Math.floor(
          ((1 - Math.log(Math.tan(rad) + 1 / Math.cos(rad)) / Math.PI) / 2) * n,
        ),
      ),
    ),
  ] as const;
}

const intersect = (a: MapBounds, b: MapBounds): MapBounds | null => {
  const box: MapBounds = [
    Math.max(a[0], b[0]),
    Math.max(a[1], b[1]),
    Math.min(a[2], b[2]),
    Math.min(a[3], b[3]),
  ];
  return box[0] < box[2] && box[1] < box[3] ? box : null;
};

export function* archiveTiles(
  map: HistoricMap,
  area: MapBounds | null,
  maxZoom?: number,
): Generator<WarmTile> {
  const box = area ? intersect(map.bounds, area) : map.bounds;
  if (!box) return;
  const top = Math.min(maxZoom ?? ARCHIVE_MAX_ZOOM, map.maxZoom ?? 15);
  // Sheet series leave gaps in their bounding box: skip tiles touching no sheet.
  const sheets = map.footprint?.map(ringBounds);
  for (let z = ARCHIVE_MIN_ZOOM; z <= top; z++) {
    const [x0, y0] = lonLatTile(box[0], box[3], z);
    const [x1, y1] = lonLatTile(box[2], box[1], z);
    for (let x = x0; x <= x1; x++)
      for (let y = y0; y <= y1; y++) {
        const tile = tileBounds(z, x, y);
        if (sheets && !sheets.some((sheet) => intersect(sheet, tile))) continue;
        yield {
          map: map.id,
          path: `archive/${map.id}/${z}/${x}/${y}?v=${ARCHIVE_TILE_VERSION}`,
        };
      }
  }
}

const ringBounds = (ring: number[][]): MapBounds => [
  Math.min(...ring.map((p) => p[0])),
  Math.min(...ring.map((p) => p[1])),
  Math.max(...ring.map((p) => p[0])),
  Math.max(...ring.map((p) => p[1])),
];

/** Lon/lat box of an XYZ tile. */
export function tileBounds(z: number, x: number, y: number): MapBounds {
  const n = 2 ** z,
    lat = (row: number) =>
      (Math.atan(Math.sinh(Math.PI * (1 - (2 * row) / n))) * 180) / Math.PI;
  return [(x / n) * 360 - 180, lat(y + 1), ((x + 1) / n) * 360 - 180, lat(y)];
}

export function* nativeTiles(
  map: HistoricMap,
  area: MapBounds | null,
  maxLevel?: number,
): Generator<WarmTile> {
  const box = area ? intersect(map.bounds, area) : map.bounds;
  if (!box) return;
  const corners = [
    toLks(box[0], box[1]),
    toLks(box[0], box[3]),
    toLks(box[2], box[1]),
    toLks(box[2], box[3]),
  ];
  const xs = corners.map((c) => c[0]),
    ys = corners.map((c) => c[1]);
  const top = Math.min(maxLevel ?? 11, map.maxLevel ?? 11);
  for (let level = 0; level <= top; level++) {
    const span = historyTileSpan(level);
    const [left, upper] = historyTileAt(Math.min(...xs), Math.max(...ys), span);
    const [right, lower] = historyTileAt(
      Math.max(...xs),
      Math.min(...ys),
      span,
    );
    for (let row = upper; row <= lower; row++)
      for (let column = left; column <= right; column++)
        yield {
          map: map.id,
          path: `imagery/${map.id}/${level}/${row}/${column}`,
        };
  }
}

/** Union of the town-scale archive maps' extents for a place name (e.g. "Rīga"). */
export function placeBounds(place: string): MapBounds | null {
  const maps = HISTORIC_MAPS.filter(
    (m) => isLocalMap(m) && m.place.toLowerCase() === place.toLowerCase(),
  );
  if (!maps.length) return null;
  return [
    Math.min(...maps.map((m) => m.bounds[0])),
    Math.min(...maps.map((m) => m.bounds[1])),
    Math.max(...maps.map((m) => m.bounds[2])),
    Math.max(...maps.map((m) => m.bounds[3])),
  ];
}
