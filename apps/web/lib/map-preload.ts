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
    const tx = ((lng + 180) / 360) * n;
    const ty =
      ((1 - Math.asinh(Math.tan((lat * Math.PI) / 180)) / Math.PI) / 2) * n;
    const [west, south, east, north] = layer.bounds ?? [
      20.9, 55.6, 28.3, 58.15,
    ];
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
        urls.push(
          layer.tileUrl
            .replace("{z}", String(z))
            .replace("{x}", String(x))
            .replace("{y}", String(y)),
        );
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
) {
  let next = 0;
  const pending = urls.filter((url) => (seen.get(url) ?? 0) <= Date.now());
  await Promise.all(
    Array.from({ length: Math.min(2, pending.length) }, async () => {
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
