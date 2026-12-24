"use client";
import { Undo2 } from "lucide-react";
import MapPanelHeader from "./map-panel-header";
import Switch from "./switch";
import type { MapMeasure } from "@shared/components/use-map-measure";

/** The measuring tool in the right pane: what to measure, the result and the drawing's buttons. */
export default function MapMeasurePanel({ measure }: { measure: MapMeasure }) {
  const { next } = measure;
  return (
    <section className="map-tool-panel" aria-label="Mērījums">
      <MapPanelHeader
        title="Mērīt"
        closeLabel="Beigt mērīt"
        onClose={measure.stop}
      />
      <Switch
        label="Ko mērīt"
        value={measure.mode ?? "distance"}
        options={[
          { value: "distance", label: "Attālums" },
          { value: "area", label: "Platība" },
        ]}
        onChange={measure.setMode}
      />
      <strong className="map-measure-result">{measure.result}</strong>
      <p className="map-caption">{measure.hint}</p>
      <div className="map-actions">
        <button
          type="button"
          className="button primary"
          disabled={next.disabled}
          onClick={next.run}
        >
          {next.label}
        </button>
        <button
          type="button"
          className="button"
          disabled={!measure.canUndo}
          onClick={measure.undo}
        >
          <Undo2 size={16} aria-hidden="true" /> Atcelt pēdējo
        </button>
      </div>
    </section>
  );
}
