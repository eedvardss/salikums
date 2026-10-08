import { LATVIA_TILE_BOUNDS } from "./map-layers.ts";

/** Fractional Web Mercator tile coordinates at `n` tiles per axis. */
const tileX = (lng: number, n: number) => ((lng + 180) / 360) * n;
const tileY = (lat: number, n: number) =>
  ((1 - Math.asinh(Math.tan((lat * Math.PI) / 180)) / Math.PI) / 2) * n;
const fillTemplate = (template: string, z: number, x: number, y: number) =>
  template
    .replace("{z}", String(z))
    .replace("{x}", String(x))
    .replace("{y}", String(y));

type RasterLayer = {
  tileUrl?: string;
  minzoom: number;
  maxzoom?: number;
  bounds?: [number, number, number, number];
};

/** Four native tiles around the center at the next zoom, only for enabled sources. */
export function nextDetailTiles(
  lng: number,
  lat: number,
  zoom: number,
  layers: RasterLayer[],
): string[] {
  if (![lng, lat, zoom].every(Number.isFinite) || zoom < 7 || zoom >= 19)
    return [];
  const urls: string[] = [];
  for (const layer of layers) {
    if (!layer.tileUrl?.startsWith("/api/v1/map/") || zoom < layer.minzoom)
      continue;
    // A 256px raster source uses one more source zoom than the 512px map world.
    const current = Math.round(zoom) + 1;
    const z = Math.min(current + 1, layer.maxzoom ?? 20);
    if (z <= current) continue;
    const n = 2 ** z;
    const tx = tileX(lng, n);
    const ty = tileY(lat, n);
    const [west, south, east, north] = layer.bounds ?? LATVIA_TILE_BOUNDS;
    const tileLat = (y: number) =>
      (Math.atan(Math.sinh(Math.PI * (1 - (2 * y) / n))) * 180) / Math.PI;
    for (let x = Math.floor(tx - 0.5); x <= Math.floor(tx - 0.5) + 1; x++) {
      for (let y = Math.floor(ty - 0.5); y <= Math.floor(ty - 0.5) + 1; y++) {
        if (
          x < 0 ||
          y < 0 ||
          x >= n ||
          y >= n ||
          ((x + 1) / n) * 360 - 180 < west ||
          (x / n) * 360 - 180 > east ||
          tileLat(y) < south ||
          tileLat(y + 1) > north
        )
          continue;
        urls.push(fillTemplate(layer.tileUrl, z, x, y));
      }
    }
  }
  return [...new Set(urls)];
}

/** Background work yields to every pan/zoom; never starts a viewport-sized burst. */
export async function preloadDetailTiles(
  urls: string[],
  signal: AbortSignal,
  seen: Map<string, number>,
  request: typeof fetch = fetch,
  concurrency = 2,
) {
  let next = 0;
  const pending = urls.filter((url) => (seen.get(url) ?? 0) <= Date.now());
  await Promise.all(
    Array.from({ length: Math.min(concurrency, pending.length) }, async () => {
      while (!signal.aborted && next < pending.length) {
        const url = pending[next++];
        try {
          const response = await request(url, { signal, priority: "low" });
          if (!response.ok) continue;
          await response.arrayBuffer();
          if (signal.aborted) return;
          seen.delete(url);
          seen.set(url, Date.now() + 10 * 60 * 1000);
          while (seen.size > 256) seen.delete(seen.keys().next().value!);
        } catch {
          // A speculative request cannot add a visible source error.
        }
      }
    }),
  );
}

/**
 * Every tile of one source zoom that covers `bounds`, widened by `ring` tiles,
 * nearest the view center first, so a toggle or pan finds them in cache.
 */
export function viewportTiles(
  template: string,
  bounds: [number, number, number, number],
  z: number,
  center: [number, number],
  ring = 1,
  limit = 120,
): string[] {
  if (!Number.isInteger(z) || z < 0 || bounds.some((v) => !Number.isFinite(v)))
    return [];
  const n = 2 ** z;
  const clamp = (v: number) => Math.min(n - 1, Math.max(0, v));
  const x0 = clamp(Math.floor(tileX(bounds[0], n)) - ring);
  const x1 = clamp(Math.floor(tileX(bounds[2], n)) + ring);
  const y0 = clamp(Math.floor(tileY(bounds[3], n)) - ring);
  const y1 = clamp(Math.floor(tileY(bounds[1], n)) + ring);
  const cx = tileX(center[0], n) - 0.5;
  const cy = tileY(center[1], n) - 0.5;
  const tiles: [number, number, number][] = [];
  for (let x = x0; x <= x1; x++)
    for (let y = y0; y <= y1; y++)
      tiles.push([x, y, Math.hypot(x - cx, y - cy)]);
  return tiles
    .sort((a, b) => a[2] - b[2])
    .slice(0, limit)
    .map(([x, y]) => fillTemplate(template, z, x, y));
}

type StyleLike = {
  sources?: Record<string, unknown>;
  layers?: { source?: string; layout?: { visibility?: string } }[];
};

/** Our own vector tile sources that currently have a visible layer. */
export function visibleVectorSources(style: StyleLike) {
  const shown = new Set(
    (style.layers ?? [])
      .filter((layer) => layer.source && layer.layout?.visibility !== "none")
      .map((layer) => layer.source as string),
  );
  const result: {
    template: string;
    minzoom: number;
    maxzoom: number;
  }[] = [];
  for (const [id, source] of Object.entries(style.sources ?? {})) {
    const spec = source as {
      type?: string;
      tiles?: string[];
      minzoom?: number;
      maxzoom?: number;
    };
    const template = spec.tiles?.[0];
    if (
      spec.type !== "vector" ||
      !shown.has(id) ||
      !template?.startsWith("/api/v1/map/")
    )
      continue;
    result.push({
      template,
      minzoom: spec.minzoom ?? 0,
      maxzoom: spec.maxzoom ?? 22,
    });
  }
  return result;
}
