"use client";
import { useEffect, useRef, useState } from "react";
import type {
  GeoJSONSource,
  Map as MapLibreMap,
  MapMouseEvent,
} from "maplibre-gl";
import { Undo2 } from "lucide-react";
import MapPanelHeader from "./map-panel-header";
import Switch from "./switch";
import {
  formatMeasurement,
  measurementFeatures,
  type MeasureMode,
} from "@shared/lib/map-measure";

type Position = [number, number];
/** Clicking within this many pixels of the first vertex closes an area. */
const CLOSE_RING_PX = 14;

/** Distance and area measurement drawn on the map, with its sidebar panel. */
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
  const panel = mode && (
    <section className="map-tool-panel" aria-label="Mērījums">
      <MapPanelHeader title="Mērīt" closeLabel="Beigt mērīt" onClose={stop} />
      <Switch
        label="Ko mērīt"
        value={mode}
        options={[
          { value: "distance", label: "Attālums" },
          { value: "area", label: "Platība" },
        ]}
        onChange={setMode}
      />
      <strong className="map-measure-result">
        {formatMeasurement(
          mode,
          points.length && cursor ? [...points, cursor] : points,
        )}
      </strong>
      <p className="map-caption">
        {finished
          ? "Aptuvens mērījums."
          : remaining > 0
            ? `Atzīmē vēl ${remaining} ${remaining === 1 ? "punktu" : "punktus"} kartē.`
            : mode === "area"
              ? "Vari arī noslēgt laukumu, spiežot pirmo punktu."
              : "Spied Pabeigt, lai saglabātu mērījumu kartē."}
      </p>
      <div className="map-actions">
        <button
          type="button"
          className="button primary"
          disabled={!finished && points.length < required}
          onClick={finished ? restart : finish}
        >
          {finished ? "Jauns mērījums" : "Pabeigt"}
        </button>
        <button
          type="button"
          className="button"
          disabled={!points.length}
          onClick={() => {
            setFinished(false);
            setCursor(null);
            setPoints((previous) => previous.slice(0, -1));
          }}
        >
          <Undo2 size={16} aria-hidden="true" /> Atcelt pēdējo
        </button>
      </div>
    </section>
  );

  return { mode, setMode, stop, handleClick, panel };
}
