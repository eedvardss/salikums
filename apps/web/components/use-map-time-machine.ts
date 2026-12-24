"use client";
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type RefObject,
} from "react";
import type { Map as MapLibreMap } from "maplibre-gl";
import type { HistoryCamera } from "@shared/lib/map-history-comparison";
import { exitMapFullscreen } from "@shared/lib/map-controls";

const cameraOf = (map: MapLibreMap): HistoryCamera => ({
  center: map.getCenter().toArray(),
  zoom: map.getZoom(),
});

/**
 * The time machine replaces the map with historical imagery of the same view.
 * Closing it returns focus to the control that opened it.
 */
export function useMapTimeMachine(
  map: MapLibreMap | null,
  root: RefObject<HTMLElement | null>,
) {
  const [camera, setCamera] = useState<HistoryCamera | null>(null);
  const trigger = useRef<HTMLElement | null>(null);
  const active = !!camera;

  const close = useCallback(() => {
    setCamera(null);
    requestAnimationFrame(() => trigger.current?.focus());
  }, []);

  async function open() {
    if (!map || !root.current) return;
    await exitMapFullscreen(map, root.current);
    map.stop();
    trigger.current = document.activeElement as HTMLElement | null;
    setCamera(cameraOf(map));
  }

  useEffect(() => {
    if (!active || !map) return;
    const follow = () => setCamera(cameraOf(map));
    map.on("moveend", follow);
    return () => {
      map.off("moveend", follow);
    };
  }, [map, active]);

  // The history sidebar starts below the search and tool panel.
  useLayoutEffect(() => {
    const page = root.current;
    const panel = page?.querySelector<HTMLElement>(".map-command-panel");
    if (!active || !page || !panel) return;
    const size = () =>
      page.style.setProperty(
        "--history-panel-bottom",
        `${panel.offsetTop + panel.offsetHeight + 12}px`,
      );
    const observer = new ResizeObserver(size);
    observer.observe(panel);
    size();
    return () => observer.disconnect();
  }, [root, active]);

  return { camera, open, close, dismiss: () => setCamera(null) };
}
