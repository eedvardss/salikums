/** Stable, bounded queries for viewport-dependent point layers. */
export type MapBounds = readonly [number, number, number, number];
export type MapViewportPlan =
  | { status: "ready"; viewport: MapBounds; query: MapBounds }
  | { status: "outside" | "too-wide" | "invalid" };

const COVERAGE: MapBounds = [20.8, 55.5, 28.4, 58.2];
const MAX_WIDTH = 0.5;
const MAX_HEIGHT = 0.35;
const CACHE_TTL_MS = 5 * 60 * 1000;
const CACHE_ENTRIES = 20;
const SAME_ZOOM_TOLERANCE = 0.001;

/** Padding adds room for small pans without exceeding the server's query guard. */
export function planMapViewport(bounds: readonly number[]): MapViewportPlan {
  if (
    bounds.length !== 4 ||
    !bounds.every(Number.isFinite) ||
    bounds[0] >= bounds[2] ||
    bounds[1] >= bounds[3]
  )
    return { status: "invalid" };
  const viewport: MapBounds = [
    Math.max(COVERAGE[0], bounds[0]),
    Math.max(COVERAGE[1], bounds[1]),
    Math.min(COVERAGE[2], bounds[2]),
    Math.min(COVERAGE[3], bounds[3]),
  ];
  const [west, south, east, north] = viewport;
  if (west >= east || south >= north) return { status: "outside" };
  const width = east - west;
  const height = north - south;
  // Validate the visible extent before adding padding; never silently omit its edges.
  if (width > MAX_WIDTH || height > MAX_HEIGHT) return { status: "too-wide" };
  // A tiny numerical margin prevents padded spans rounding above the API limit.
  const padX = Math.max(
    0,
    Math.min(width * 0.2, (MAX_WIDTH - width - 1e-7) / 2),
  );
  const padY = Math.max(
    0,
    Math.min(height * 0.2, (MAX_HEIGHT - height - 1e-7) / 2),
  );
  const query: MapBounds = [
    Math.max(COVERAGE[0], west - padX),
    Math.max(COVERAGE[1], south - padY),
    Math.min(COVERAGE[2], east + padX),
    Math.min(COVERAGE[3], north + padY),
  ];
  return { status: "ready", viewport, query };
}

export type ViewportCacheEntry<T> = {
  kind: string;
  query: MapBounds;
  zoom: number;
  expires: number;
  data: T;
};
export type MapViewportCache<T> = Map<string, ViewportCacheEntry<T>>;

function contains(outer: MapBounds, inner: MapBounds): boolean {
  return (
    outer[0] <= inner[0] &&
    outer[1] <= inner[1] &&
    outer[2] >= inner[2] &&
    outer[3] >= inner[3]
  );
}

/**
 * Return the original response, including its limited flag. The padded response
 * must not be presented as complete when the provider truncated it. A new zoom
 * always asks the provider again, so zooming into a dense area can reveal records.
 * The caller retains offscreen padded features in the source; MapLibre clips them.
 */
export function findMapViewport<T>(
  cache: MapViewportCache<T>,
  kind: string,
  viewport: MapBounds,
  zoom: number,
  now = Date.now(),
): T | undefined {
  if (!Number.isFinite(zoom)) return undefined;
  let match: [string, ViewportCacheEntry<T>] | undefined;
  let smallestArea = Infinity;
  for (const [key, entry] of cache) {
    if (entry.expires <= now) {
      cache.delete(key);
      continue;
    }
    if (
      entry.kind !== kind ||
      Math.abs(entry.zoom - zoom) > SAME_ZOOM_TOLERANCE ||
      !contains(entry.query, viewport)
    )
      continue;
    const response =
      entry.data && typeof entry.data === "object"
        ? (entry.data as Record<string, unknown>)
        : undefined;
    const aggregates =
      response?.aggregates === true ||
      (response?.aggregates !== false && response?.mode === "overview");
    // A centroid for a larger query may lie outside the newly visible area even
    // though some of its contributing records are inside. Requery aggregates.
    if (
      aggregates &&
      !entry.query.every((value, index) => value === viewport[index])
    )
      continue;
    const area =
      (entry.query[2] - entry.query[0]) * (entry.query[3] - entry.query[1]);
    if (area < smallestArea) {
      match = [key, entry];
      smallestArea = area;
    }
  }
  if (!match) return undefined;
  cache.delete(match[0]);
  cache.set(match[0], match[1]);
  return match[1].data;
}

/** Caller also guards publication with the same signal; aborted replies never cache. */
export function rememberMapViewport<T>(
  cache: MapViewportCache<T>,
  kind: string,
  plan: Extract<MapViewportPlan, { status: "ready" }>,
  zoom: number,
  data: T,
  signal: AbortSignal,
  now = Date.now(),
): void {
  if (signal.aborted || !Number.isFinite(zoom)) return;
  const key = JSON.stringify([kind, ...plan.query, zoom]);
  for (const [existingKey, entry] of cache)
    if (entry.expires <= now) cache.delete(existingKey);
  cache.delete(key);
  cache.set(key, {
    kind,
    query: [...plan.query],
    zoom,
    expires: now + CACHE_TTL_MS,
    data,
  });
  while (cache.size > CACHE_ENTRIES) cache.delete(cache.keys().next().value!);
}

/** Every zoom requests the actual visible area; the provider bounds its representation. */
export function planPropertyViewport(bounds: readonly number[], zoom: number) {
  const detail = planMapViewport(bounds);
  if (
    detail.status === "invalid" ||
    detail.status === "outside" ||
    !Number.isFinite(zoom)
  )
    return {
      status:
        detail.status === "outside"
          ? ("outside" as const)
          : ("invalid" as const),
    };
  const viewport: MapBounds = [
    Math.max(COVERAGE[0], bounds[0]),
    Math.max(COVERAGE[1], bounds[1]),
    Math.min(COVERAGE[2], bounds[2]),
    Math.min(COVERAGE[3], bounds[3]),
  ];
  // Do not pad aggregate queries: their centers must remain in the visible box.
  return {
    status: "ready" as const,
    viewport,
    query: viewport,
    queryZoom: Math.floor(zoom),
    overview: zoom < 12 || detail.status === "too-wide",
  };
}
