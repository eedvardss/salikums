"use client";
import { BookOpen, Info, X } from "lucide-react";
import type { HistoricMap } from "@shared/lib/map-history-catalog";
import Select from "@shared/components/select";

export type HistorySide = "left" | "right";
/** At most one of the two reference panels is open below the controls. */
export type HistoryPanel = "catalog" | "sources" | null;

function HistoricMapSelect({
  label,
  value,
  maps,
  onChange,
}: {
  label: string;
  value: string;
  maps: HistoricMap[];
  onChange: (id: string) => void;
}) {
  return (
    <Select
      label={label}
      value={value}
      onValueChange={onChange}
      options={maps.map((map) => ({
        value: map.id,
        label: `${map.date} · ${map.name}`,
        triggerLabel: `${map.date} · ${map.name}`,
      }))}
    />
  );
}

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
  const leftLabel = compare ? "Kreisā karte" : "Vēsturiskā karte";
  const togglePanel = (toggled: HistoryPanel) =>
    onPanelChange(panel === toggled ? null : toggled);
  return (
    <div className="tm-sidebar-controls">
      <div className="tm-sidebar-heading">
        <h2>Laika mašīna</h2>
        <button
          onClick={onClose}
          aria-label="Atgriezties kartē"
          title="Atgriezties kartē"
        >
          <X size={19} />
        </button>
      </div>
      <div
        className="tm-view-modes"
        data-compare={compare}
        aria-label="Vēstures skats"
      >
        <button aria-pressed={!compare} onClick={() => onCompareChange(false)}>
          Viena karte
        </button>
        <button aria-pressed={compare} onClick={() => onCompareChange(true)}>
          Salīdzināt
        </button>
      </div>
      <div className="tm-map-choices" data-compare={compare}>
        <label>
          <span>{leftLabel}</span>
          <HistoricMapSelect
            label={leftLabel}
            value={left}
            maps={maps}
            onChange={(id) => onChoose(id, "left")}
          />
        </label>
        <div
          className="tm-comparison-choice"
          data-open={compare}
          inert={!compare}
          aria-hidden={!compare}
        >
          <div>
            <label>
              <span>Labā karte</span>
              <HistoricMapSelect
                label="Labā karte"
                value={right}
                maps={maps}
                onChange={(id) => onChoose(id, "right")}
              />
            </label>
          </div>
        </div>
      </div>
      <div className="tm-sidebar-actions">
        <button
          aria-expanded={panel === "catalog"}
          onClick={() => togglePanel("catalog")}
        >
          <BookOpen size={16} />
          Karšu krājums
        </button>
        <button
          aria-expanded={panel === "sources"}
          onClick={() => togglePanel("sources")}
        >
          <Info size={16} />
          Avoti
        </button>
      </div>
    </div>
  );
}
