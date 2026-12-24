"use client";
import { BookOpen, Info, X } from "lucide-react";
import type { HistoryControlsProps } from "@shared/components/map-history-controls-props";
import Select from "@shared/components/select";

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
  const leftLabel = compare ? "Kreisā karte" : "Vēsturiskā karte";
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
          <Select
            label={leftLabel}
            value={left}
            options={options}
            onValueChange={(id) => onChoose(id, "left")}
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
              <Select
                label="Labā karte"
                value={right}
                options={options}
                onValueChange={(id) => onChoose(id, "right")}
              />
            </label>
          </div>
        </div>
      </div>
      <div className="tm-sidebar-actions">
        <button
          aria-expanded={panel === "catalog"}
          onClick={() => onTogglePanel("catalog")}
        >
          <BookOpen size={16} />
          Karšu krājums
        </button>
        <button
          aria-expanded={panel === "sources"}
          onClick={() => onTogglePanel("sources")}
        >
          <Info size={16} />
          Avoti
        </button>
      </div>
    </div>
  );
}
