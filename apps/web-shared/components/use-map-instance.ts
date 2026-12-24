"use client";
import {
  useEffect,
  useEffectEvent,
  useRef,
  useState,
  type RefObject,
} from "react";
import type * as maplibregl from "maplibre-gl";
import type { MapMouseEvent } from "maplibre-gl";
import { MAP_LAYERS } from "@shared/lib/map-catalog";
import { installMapControls } from "@shared/lib/map-controls";
import { measureMapReadiness } from "@shared/lib/map-performance";
import { createTileRetry, recreateSource } from "@shared/lib/map-retry";
import { createExplorerMap, installBaseLayers } from "@shared/lib/map-setup";
import { sourceErrorNotice } from "@shared/lib/map-source-errors";
import type { MapUrlState } from "@shared/lib/map-url-state";

/**
 * The explorer's MapLibre map, in two steps. `useMapInstance` holds the map
 * and its state; call it first so the map-bound hooks can take `map`. Then
 * `useMapInstanceMount`, called after those hooks, creates the map: effects
 * clean up in call order, so their cleanup still sees the map before removal.
 */
export function useMapInstance() {
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [readiness, setReadiness] = useState<ReturnType<
    typeof measureMapReadiness
  > | null>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  return {
    mapRef,
    /** Development timings of the current map, once it is created. */
    readiness,
    setReadiness,
    ready,
    setReady,
    error,
    setError,
    /** The map, once its style and base layers are installed. */
    map: ready ? mapRef.current : null,
  };
}

type MapInstance = ReturnType<typeof useMapInstance>;

export type MapInstanceEvents = {
  click: (event: MapMouseEvent) => void;
  moveEnd: () => void;
  /** The map is about to be removed. */
  remove: () => void;
};

/** Creates the map with its controls, base layers, tile retries and error notices. */
export function useMapInstanceMount(
  instance: MapInstance,
  canvas: RefObject<HTMLDivElement | null>,
  root: RefObject<HTMLElement | null>,
  restored: MapUrlState,
  onLayerError: (message: string) => void,
  events: MapInstanceEvents,
) {
  // MapLibre listeners are bound once; they call the latest render's handlers.
  const onClick = useEffectEvent((event: MapMouseEvent) => events.click(event));
  const onMoveEnd = useEffectEvent(() => events.moveEnd());
  const onRemove = useEffectEvent(() => events.remove());
  const { mapRef, setReadiness, setReady, setError } = instance;

  useEffect(() => {
    const container = canvas.current;
    const page = root.current;
    if (!container || !page) return;
    setReady(false);
    let m: maplibregl.Map;
    try {
      m = createExplorerMap(container, restored.camera);
    } catch {
      setError(
        "Šajā pārlūkā karti neizdevās atvērt. Adrešu un uzņēmumu meklēšana joprojām ir pieejama.",
      );
      return;
    }
    mapRef.current = m;
    if (process.env.NODE_ENV === "development")
      (window as unknown as { __salikumsMap?: unknown }).__salikumsMap = m;
    setReadiness(measureMapReadiness(m));
    const removeControls = installMapControls(m, page);
    // Install overlays as soon as the style is parsed, alongside base-map tiles.
    m.once("style.load", () => {
      installBaseLayers(m, restored.buildings3d);
      setReady(true);
      setError("");
    });
    const tileRetry = createTileRetry((id) => {
      try {
        recreateSource(m as never, id);
      } catch {
        // The source was removed while the retry waited.
      }
    });
    m.on("idle", () => {
      for (const id of Object.keys(m.getStyle().sources))
        if (m.isSourceLoaded(id)) tileRetry.succeeded(id);
    });
    m.on("remove", () => tileRetry.dispose());
    m.on("error", (event) => {
      const sourceId = (event as { sourceId?: string }).sourceId;
      if (sourceId && (event as { tile?: unknown }).tile)
        tileRetry.report(sourceId);
      const notice = sourceErrorNotice(sourceId, MAP_LAYERS);
      if (notice?.scope === "layer") onLayerError(notice.message);
      else if (notice?.scope === "map") setError(notice.message);
    });
    m.on("moveend", () => onMoveEnd());
    m.on("click", (event) => onClick(event));
    const resize = new ResizeObserver(() => m.resize());
    resize.observe(container);
    return () => {
      mapRef.current = null;
      setReadiness(null);
      onRemove();
      removeControls();
      resize.disconnect();
      m.remove();
    };
  }, [restored]);
}
