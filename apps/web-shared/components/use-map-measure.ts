"use client";
import { useEffect, useRef, useState } from "react";
import type {
  GeoJSONSource,
  Map as MapLibreMap,
  MapMouseEvent,
} from "maplibre-gl";
import {
  formatMeasurement,
  measurementFeatures,
  type MeasureMode,
} from "../lib/map-measure";

type Position = [number, number];
/** Clicking within this many pixels of the first vertex closes an area. */
const CLOSE_RING_PX = 14;

/** Distance and area measurement drawn on the map; each site lays out its own panel. */
export function useMapMeasure(map: MapLibreMap | null) {
  const [mode, setMode] = useState<MeasureMode | null>(null);
  const [points, setPoints] = useState<Position[]>([]);
  const [cursor, setCursor] = useState<Position | null>(null);
  const [finished, setFinished] = useState(false);
  const frame = useRef(0);
  const required = mode === "area" ? 3 : 2;

  const finish = () => {
    setFinished(true);
    setCursor(null);
  };
  const restart = () => {
    setPoints([]);
    setCursor(null);
    setFinished(false);
  };
  const stop = () => {
    setMode(null);
    restart();
  };

  useEffect(() => {
    setFinished(false);
    setCursor(null);
  }, [mode]);

  // A dashed segment follows the pointer, updated at most once per frame.
  const drawing = !!mode && !finished && points.length > 0;
  useEffect(() => {
    if (!map || !drawing) return;
    let latest: Position | null = null;
    const move = (event: MapMouseEvent) => {
      if (map.isMoving()) return;
      latest = [event.lngLat.lng, event.lngLat.lat];
      if (!frame.current)
        frame.current = requestAnimationFrame(() => {
          frame.current = 0;
          if (!map.isMoving()) setCursor(latest);
        });
    };
    const clear = () => {
      cancelAnimationFrame(frame.current);
      frame.current = 0;
      setCursor(null);
    };
    map.on("mousemove", move);
    map.on("mouseout", clear);
    map.on("dragstart", clear);
    return () => {
      cancelAnimationFrame(frame.current);
      frame.current = 0;
      map.off("mousemove", move);
      map.off("mouseout", clear);
      map.off("dragstart", clear);
    };
  }, [map, drawing]);

  useEffect(() => {
    if (!map) return;
    map.getCanvas().style.cursor = mode && !finished ? "crosshair" : "";
    if (mode) map.doubleClickZoom.disable();
    else map.doubleClickZoom.enable();
  }, [map, mode, finished]);

  useEffect(() => {
    map?.getSource<GeoJSONSource>("measurement")?.setData({
      type: "FeatureCollection",
      features: measurementFeatures(
        mode ?? "distance",
        points,
        cursor,
        finished,
      ),
    });
  }, [map, points, cursor, mode, finished]);

  /** Add a vertex, or close the ring when the first area vertex is clicked. */
  const handleClick = (event: MapMouseEvent) => {
    cancelAnimationFrame(frame.current);
    frame.current = 0;
    setCursor(null);
    if (finished) return;
    if (mode === "area" && points.length >= 3) {
      const start = event.target.project(points[0]);
      if (
        Math.hypot(start.x - event.point.x, start.y - event.point.y) <=
        CLOSE_RING_PX
      )
        return finish();
    }
    setPoints((previous) => [
      ...previous,
      [event.lngLat.lng, event.lngLat.lat],
    ]);
  };

  const remaining = required - points.length;
  let hint = "Spied Pabeigt, lai saglabātu mērījumu kartē.";
  if (finished) hint = "Aptuvens mērījums.";
  else if (remaining > 0)
    hint = `Atzīmē vēl ${remaining} ${remaining === 1 ? "punktu" : "punktus"} kartē.`;
  else if (mode === "area")
    hint = "Vari arī noslēgt laukumu, spiežot pirmo punktu.";

  return {
    mode,
    setMode,
    stop,
    handleClick,
    /** The length or area so far, with the segment under the pointer. */
    result: formatMeasurement(
      mode ?? "distance",
      points.length && cursor ? [...points, cursor] : points,
    ),
    /** What to do next. */
    hint,
    /** The main button: finishes the drawing, then starts a new one. */
    next: finished
      ? { label: "Jauns mērījums", disabled: false, run: restart }
      : { label: "Pabeigt", disabled: points.length < required, run: finish },
    canUndo: points.length > 0,
    undo() {
      setFinished(false);
      setCursor(null);
      setPoints((previous) => previous.slice(0, -1));
    },
  };
}

export type MapMeasure = ReturnType<typeof useMapMeasure>;
