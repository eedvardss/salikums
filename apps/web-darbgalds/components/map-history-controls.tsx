"use client";
import { BookOpen, Info } from "lucide-react";
import type { HistoricMap } from "@shared/lib/map-history-catalog";
import MapPanelHeader from "./map-panel-header";
import SelectField from "./select-field";
import Switch from "./switch";

export type HistorySide = "left" | "right";
/** At most one of the two reference panels is open below the controls. */
export type HistoryPanel = "catalog" | "sources" | null;

/** Sidebar controls: one map or a comparison, which maps, and what to read about them. */
export default function HistoryControls({
  compare,
  left,
  right,
  maps,
  panel,
  onCompareChange,
  onChoose,
  onPanelChange,
  onClose,
}: {
  compare: boolean;
  left: string;
  right: string;
  maps: HistoricMap[];
  panel: HistoryPanel;
  onCompareChange: (compare: boolean) => void;
  onChoose: (id: string, side: HistorySide) => void;
  onPanelChange: (panel: HistoryPanel) => void;
  onClose: () => void;
}) {
  const options = maps.map((map) => ({
    value: map.id,
    label: `${map.date} · ${map.name}`,
  }));
  const togglePanel = (toggled: HistoryPanel) =>
    onPanelChange(panel === toggled ? null : toggled);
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
            onClick={() => togglePanel("catalog")}
          >
            <BookOpen size={16} aria-hidden="true" />
            Karšu krājums
          </button>
          <button
            type="button"
            className="text-action"
            aria-expanded={panel === "sources"}
            onClick={() => togglePanel("sources")}
          >
            <Info size={16} aria-hidden="true" />
            Avoti
          </button>
        </div>
      </div>
    </>
  );
}
