import {
  Footprints,
  History,
  Info,
  Ruler,
  type LucideIcon,
} from "lucide-react";
import type { MapExplorerState } from "@shared/components/use-map-explorer";
import styles from "./map-tools.module.css";

export type MapTool = {
  label: string;
  /** What it is for, in one line. */
  purpose: string;
  icon: LucideIcon;
  on: boolean;
  disabled: boolean;
  toggle: () => void;
};

/** Measuring, the 15-minute view, the time machine and the sources. */
export function useMapTools(explorer: MapExplorerState): MapTool[] {
  const { panels, walk, measure, history, ready } = explorer;
  const past = !!history.camera;
  return [
    {
      label: "Mērīt",
      purpose: "Attālums vai platība starp punktiem kartē",
      icon: Ruler,
      on: !past && !!measure.mode,
      disabled: !ready,
      toggle: panels.toggleMeasure,
    },
    {
      label: "15 minūtes",
      purpose: "Kas sasniedzams kājām vai ar auto",
      icon: Footprints,
      on: !past && walk.open,
      disabled: !ready,
      toggle: explorer.toggleWalk,
    },
    {
      label: "Laika mašīna",
      purpose: "Tā pati vieta senās kartēs un aerofoto",
      icon: History,
      on: past,
      disabled: !ready,
      toggle: panels.toggleHistory,
    },
    {
      label: "Avoti",
      purpose: "No kurienes ir kartes dati un cik tie precīzi",
      icon: Info,
      on: !past && panels.sourcesOpen,
      disabled: !ready,
      toggle: panels.toggleSources,
    },
  ];
}

export default function MapTools({ tools }: { tools: MapTool[] }) {
  return (
    <div className={styles.tools} role="group" aria-label="Kartes rīki">
      {tools.map(({ label, icon: Icon, on, disabled, toggle }) => (
        <button
          key={label}
          type="button"
          aria-pressed={on}
          disabled={disabled}
          onClick={toggle}
        >
          <Icon size={16} aria-hidden="true" />
          {label}
        </button>
      ))}
    </div>
  );
}
