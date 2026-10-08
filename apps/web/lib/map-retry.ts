/** Coalesce failures without losing the last retry when the map is stationary. */
export function createMapRetry(refresh: () => void, interval = 30_000) {
  let retryAt = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let disposed = false;
  return {
    schedule() {
      if (disposed || timer !== undefined) return;
      timer = setTimeout(
        () => {
          timer = undefined;
          retryAt = Date.now() + interval;
          refresh();
        },
        Math.max(0, retryAt - Date.now()),
      );
    },
    dispose() {
      disposed = true;
      clearTimeout(timer);
      timer = undefined;
    },
  };
}

const TILE_RETRY_DELAYS = [300, 900, 2500, 6000, 15_000];

/**
 * MapLibre never retries a tile that failed once: it stays blank until the camera
 * moves far enough to request it again, which looks like "parts load only when I
 * zoom or look straight at them". After a failure the source is reloaded (one
 * coalesced reload per source, with backoff, a bounded number of times).
 */
export function createTileRetry(
  reload: (sourceId: string) => void,
  delays = TILE_RETRY_DELAYS,
) {
  const attempts = new Map<string, number>();
  const timers = new Map<string, ReturnType<typeof setTimeout>>();
  const failed = new Set<string>();
  let disposed = false;
  return {
    report(sourceId: string) {
      failed.add(sourceId);
      if (disposed || timers.has(sourceId)) return;
      const attempt = attempts.get(sourceId) ?? 0;
      if (attempt >= delays.length) return;
      attempts.set(sourceId, attempt + 1);
      timers.set(
        sourceId,
        setTimeout(() => {
          timers.delete(sourceId);
          if (!disposed) {
            failed.delete(sourceId);
            reload(sourceId);
          }
        }, delays[attempt]),
      );
    },
    /** The source finished loading without errors: start fresh next time. */
    succeeded(sourceId: string) {
      // MapLibre's idle/isSourceLoaded also includes errored tiles. Only a
      // retry generation with no reported failures can replenish its budget.
      if (!failed.has(sourceId) && !timers.has(sourceId))
        attempts.delete(sourceId);
    },
    dispose() {
      disposed = true;
      for (const timer of timers.values()) clearTimeout(timer);
      timers.clear();
      failed.clear();
    },
  };
}

type StyleLayer = { id: string; source?: string; [key: string]: unknown };
type StyleLike = {
  sources: Record<string, unknown>;
  layers: StyleLayer[];
};
type MapLike = {
  getStyle(): StyleLike;
  removeLayer(id: string): unknown;
  removeSource(id: string): unknown;
  addSource(id: string, source: never): unknown;
  addLayer(layer: never, before?: string): unknown;
  getSource(id: string): unknown;
};

/**
 * Recreate one tile source and its layers. After a tile failed once, MapLibre's
 * own reload paths (setTiles, refreshTiles) leave the replacement tiles loading
 * forever; a fresh source is the reliable recovery.
 */
export function recreateSource(map: MapLike, id: string) {
  const style = map.getStyle();
  const source = style.sources[id];
  if (!source || !map.getSource(id)) return false;
  const owned = style.layers.filter((layer) => layer.source === id);
  const before = (layer: StyleLayer) => {
    const index = style.layers.indexOf(layer);
    return style.layers.slice(index + 1).find((next) => next.source !== id)?.id;
  };
  const order = owned.map((layer) => [layer, before(layer)] as const);
  for (const layer of [...owned].reverse()) map.removeLayer(layer.id);
  map.removeSource(id);
  map.addSource(id, source as never);
  for (const [layer, next] of order) map.addLayer(layer as never, next);
  return true;
}
