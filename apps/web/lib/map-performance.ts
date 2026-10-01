import type { Map as MapLibreMap } from "maplibre-gl";

const MAX_MEASURES = 1000;

function measureBounded(name: string, options: PerformanceMeasureOptions) {
  if (performance.getEntriesByName(name, "measure").length >= MAX_MEASURES)
    performance.clearMeasures(name);
  performance.measure(name, options);
}

/** Development timings include source discovery, API data, worker tiles and paint. */
export function measureMapReadiness(map: MapLibreMap) {
  const noop = () => {};
  if (process.env.NODE_ENV !== "development")
    return { sourcesReady: noop, beginData: () => noop };
  let started = performance.now();
  let motionEnded = started;
  let pending = true;
  let initial = true;
  let sourcesReady = false;
  let dataRequests = 0;
  let active = true;
  const tileStarts = new Map<string, number>();
  map.on("sourcedataloading", (event) => {
    if (!active || !event.coord) return;
    if (tileStarts.size >= 1000) tileStarts.clear();
    tileStarts.set(`${event.sourceId}/${event.coord.key}`, performance.now());
  });
  map.on("sourcedata", (event) => {
    if (!active || !event.coord) return;
    const key = `${event.sourceId}/${event.coord.key}`;
    const start = tileStarts.get(key);
    if (start === undefined) return;
    tileStarts.delete(key);
    const timings = event.resourceTiming ?? event.tile?.resourceTiming ?? [];
    measureBounded("salikums-map:tile-ready", {
      start,
      end: performance.now(),
      detail: {
        source: event.sourceId,
        tile: event.coord.canonical,
        requests: timings.map((timing: PerformanceResourceTiming) => ({
          url: timing.name,
          entryType: timing.entryType,
          ms: timing.duration,
          // MapLibre may provide a fallback worker measure here. Only actual
          // resource entries distinguish transport from delayed worker work.
          requestStart: timing.requestStart,
          responseEnd: timing.responseEnd,
          bytes: timing.encodedBodySize,
        })),
      },
    });
  });
  map.on("sourcedataabort", (event) => {
    if (event.coord) tileStarts.delete(`${event.sourceId}/${event.coord.key}`);
  });
  const record = () => {
    if (!active || !sourcesReady || dataRequests || !pending || !map.loaded())
      return;
    const now = performance.now();
    measureBounded(
      initial ? "salikums-map:first-render" : "salikums-map:view-ready",
      {
        start: started,
        end: now,
        detail: {
          zoom: map.getZoom(),
          afterMotionMs: Math.max(0, now - motionEnded),
        },
      },
    );
    initial = false;
    pending = false;
  };
  map.on("movestart", () => {
    started = performance.now();
    pending = true;
  });
  map.on("moveend", () => {
    motionEnded = performance.now();
  });
  map.on("idle", record);
  map.on("remove", () => {
    active = false;
    tileStarts.clear();
  });
  return {
    sourcesReady: () => {
      sourcesReady = true;
      map.triggerRepaint();
    },
    beginData: () => {
      dataRequests++;
      let finished = false;
      return () => {
        if (finished) return;
        finished = true;
        dataRequests--;
        if (active) map.triggerRepaint();
      };
    },
  };
}
