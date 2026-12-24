"use client";
import { Undo2, X } from "lucide-react";
import type { MapMeasure } from "@shared/components/use-map-measure";

/** Sidebar panel of the measuring tool: what to measure, the result and the drawing's buttons. */
export default function MapMeasurePanel({ measure }: { measure: MapMeasure }) {
  const { mode, setMode, next } = measure;
  return (
    <section className="map-measure-panel" aria-label="Mērījums">
      <div className="map-search-types">
        <button
          aria-pressed={mode === "distance"}
          onClick={() => setMode("distance")}
        >
          Attālums
        </button>
        <button aria-pressed={mode === "area"} onClick={() => setMode("area")}>
          Platība
        </button>
        <button aria-label="Beigt mērīt" onClick={measure.stop}>
          <X size={16} />
        </button>
      </div>
      <div className="map-measure-result">
        <strong>{measure.result}</strong>
        <button
          className="map-measure-finish"
          disabled={next.disabled}
          onClick={next.run}
        >
          {next.label}
        </button>
      </div>
      <div className="map-measure-footer">
        <button
          className="map-measure-undo"
          disabled={!measure.canUndo}
          onClick={measure.undo}
        >
          <Undo2 size={15} /> Atcelt pēdējo
        </button>
      </div>
      <p className="map-measure-hint">{measure.hint}</p>
    </section>
  );
}
