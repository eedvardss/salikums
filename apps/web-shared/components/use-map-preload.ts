"use client";
import { useEffect, useRef } from "react";
import type { Map as MapLibreMap } from "maplibre-gl";
import { MAP_LAYERS, MAP_LAYER_KINDS } from "@shared/lib/map-catalog";
import {
  PHOTO_TILE_URL,
  photoLevel,
  photoTileSize,
} from "@shared/lib/map-imagery";
import {
  nextDetailTiles,
  preloadDetailTiles,
  viewportTiles,
  visibleVectorSources,
} from "@shared/lib/map-preload";
import { paddedViewBounds } from "@shared/lib/map-reality";

const saveData = () =>
  !!(navigator as Navigator & { connection?: { saveData?: boolean } })
    .connection?.saveData;

/** Run `work` once the camera has rested for `delay` ms; movement cancels it. */
function onCameraRest(
  map: MapLibreMap,
  delay: number,
  work: (signal: AbortSignal) => void,
  events: ("moveend" | "styledata")[] = ["moveend"],
) {
  let abort = new AbortController();
  let timer: ReturnType<typeof setTimeout> | undefined;
  const settle = () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      if (map.isMoving() || document.hidden) return;
      abort.abort();
      abort = new AbortController();
      work(abort.signal);
    }, delay);
  };
  const cancel = () => {
    clearTimeout(timer);
    abort.abort();
  };
  for (const event of events) map.on(event, settle);
  map.on("movestart", cancel);
  settle();
  return () => {
    cancel();
    for (const event of events) map.off(event, settle);
    map.off("movestart", cancel);
  };
}

/**
 * Background tile requests that make the next pan, zoom or layer toggle find
 * its tiles cached. Every request yields to camera movement.
 */
export function useMapPreload(
  map: MapLibreMap | null,
  {
    overlays,
    vectorOverlays,
    parcels,
    buildings,
    photo,
    viewRevision,
  }: {
    overlays: Partial<Record<string, boolean>>;
    vectorOverlays: Set<string>;
    parcels: boolean;
    buildings: boolean;
    photo: boolean;
    viewRevision: number;
  },
) {
  const preloadedDetails = useRef(new Map<string, number>());
  const preloadedVectors = useRef(new Map<string, number>());
  const preloadedPhoto = useRef(new Map<string, number>());

  // Raster overlays: the four sharper tiles around the center at the next zoom.
  useEffect(() => {
    if (!map || saveData()) return;
    const abort = new AbortController();
    let started = false;
    const preload = () => {
      if (started || abort.signal.aborted || map.isMoving() || document.hidden)
        return;
      started = true;
      const center = map.getCenter();
      const urls = nextDetailTiles(
        center.lng,
        center.lat,
        map.getZoom(),
        MAP_LAYER_KINDS.filter(
          (kind) => overlays[kind] && !vectorOverlays.has(kind),
        ).map((kind) => MAP_LAYERS[kind]),
      );
      void preloadDetailTiles(urls, abort.signal, preloadedDetails.current);
    };
    const cancel = () => abort.abort();
    map.on("idle", preload);
    map.on("movestart", cancel);
    if (map.loaded()) preload();
    return () => {
      cancel();
      map.off("idle", preload);
      map.off("movestart", cancel);
    };
  }, [map, overlays, viewRevision, vectorOverlays]);

  // Vector layers: while the user looks at the map, the tiles around the view
  // (and the next zoom's center) are requested so the server has generated and
  // cached them before a pan or zoom needs them. MapLibre only asks for the
  // visible tiles, so a pan into new ground would otherwise wait on generation.
  useEffect(() => {
    if (!map || saveData()) return;
    return onCameraRest(
      map,
      400,
      (signal) => {
        const sources = visibleVectorSources(
          map.getStyle() as unknown as Parameters<
            typeof visibleVectorSources
          >[0],
        );
        if (!sources.length) return;
        const bounds = paddedViewBounds(map);
        const center = map.getCenter().toArray();
        const urls: string[] = [];
        for (const { template, minzoom, maxzoom } of sources) {
          const z = Math.min(
            maxzoom,
            Math.max(minzoom, Math.floor(map.getZoom())),
          );
          urls.push(...viewportTiles(template, bounds, z, center, 1, 40));
          if (z < maxzoom)
            urls.push(...viewportTiles(template, bounds, z + 1, center, 0, 4));
        }
        void preloadDetailTiles(
          [...new Set(urls)],
          signal,
          preloadedVectors.current,
          fetch,
          4,
        );
      },
      ["moveend", "styledata"],
    );
  }, [map, overlays, vectorOverlays, parcels, buildings]);

  // Foto karte tiles for the current view are fetched into the cache while the
  // street map is shown (and a ring around the view while photo is shown), so a
  // toggle, pan or zoom finds them already local instead of waiting on a fetch.
  useEffect(() => {
    if (!map || saveData()) return;
    return onCameraRest(map, 150, (signal) => {
      if (map.getZoom() < 4) return;
      const bounds = paddedViewBounds(map);
      const center = map.getCenter().toArray();
      const level = photoLevel(map.getZoom(), photoTileSize());
      const view = (z: number, ring: number, limit: number) =>
        viewportTiles(PHOTO_TILE_URL, bounds, z, center, ring, limit);
      // While photo is shown MapLibre loads the view itself; only the ring,
      // the next zoom's center and the parent level are worth fetching ahead.
      const urls = photo
        ? [
            ...view(level, 1, 48),
            ...(level < 17 ? view(level + 1, 0, 9) : []),
            ...(level > 4 ? view(level - 1, 0, 6) : []),
          ]
        : [
            ...view(level, 1, 72),
            ...(level < 17 ? view(level + 1, 0, 12) : []),
            ...(level > 4 ? view(level - 1, 0, 9) : []),
          ];
      void preloadDetailTiles(
        [...new Set(urls)],
        signal,
        preloadedPhoto.current,
        fetch,
        6,
      );
    });
  }, [map, photo]);
}
