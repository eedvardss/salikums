"use client";
import { BookOpen, Info } from "lucide-react";
import type { HistoryControlsProps } from "@shared/components/map-history-controls-props";
import MapPanelHeader from "@/components/map-panel-header";
import SelectField from "@/components/select-field";
import Switch from "@/components/switch";

/** Sidebar controls: one map or a comparison, which maps, and what to read about them. */
export default function HistoryControls({
  compare,
  onCompareChange,
  options,
  left,
  right,
  onChoose,
  panel,
  onTogglePanel,
  onClose,
}: HistoryControlsProps) {
  return (
    <>
      <MapPanelHeader
        title="Laika mašīna"
        closeLabel="Atgriezties kartē"
        onClose={onClose}
      />
      <div className="tm-controls">
        <Switch
          label="Vēstures skats"
          value={compare ? "compare" : "single"}
          options={[
            { value: "single", label: "Viena karte" },
            { value: "compare", label: "Salīdzināt" },
          ]}
          onChange={(view) => onCompareChange(view === "compare")}
        />
        <SelectField
          label={compare ? "Kreisā karte" : "Vēsturiskā karte"}
          value={left}
          options={options}
          onChange={(id) => onChoose(id, "left")}
        />
        {compare && (
          <SelectField
            label="Labā karte"
            value={right}
            options={options}
            onChange={(id) => onChoose(id, "right")}
          />
        )}
        <div className="tm-references">
          <button
            type="button"
            className="text-action"
            aria-expanded={panel === "catalog"}
            onClick={() => onTogglePanel("catalog")}
          >
            <BookOpen size={16} aria-hidden="true" />
            Karšu krājums
          </button>
          <button
            type="button"
            className="text-action"
            aria-expanded={panel === "sources"}
            onClick={() => onTogglePanel("sources")}
          >
            <Info size={16} aria-hidden="true" />
            Avoti
          </button>
        </div>
      </div>
    </>
  );
}
