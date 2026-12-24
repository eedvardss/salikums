"use client";
import type { ReactNode } from "react";
import { Car, Footprints, List, Map as MapIcon, MapPin, X } from "lucide-react";
import type {
  Position,
  TravelMode,
  WalkPlace,
  WalkResult,
} from "@shared/lib/map-walk";
import { MapInfoFooter, MapInfoProvider } from "@shared/components/map-info";
import { MapTravelControls } from "./map-travel-controls";
import { totalPlaces, travelTime } from "./map-walk-results";
import styles from "./map-walk.module.css";

type WalkPanelProps = {
  origin: Position | null;
  minutes: number;
  mode: TravelMode;
  result: WalkResult | null;
  busy: boolean;
  error: string;
  selected: WalkPlace | null;
  /** The next map click sets the origin. */
  picking: boolean;
  /** On a phone, a one-line summary that leaves the map visible. */
  compact: boolean;
  onMinutesChange: (minutes: number) => void;
  onModeChange: (mode: TravelMode) => void;
  onPickingChange: (picking: boolean) => void;
  onCompactChange: (compact: boolean) => void;
  onRetry: () => void;
  onClose: () => void;
  /** The result list. */
  children: ReactNode;
};

function PanelHeader({
  mode,
  result,
  compact,
  onCompactChange,
  onClose,
}: Pick<
  WalkPanelProps,
  "mode" | "result" | "compact" | "onCompactChange" | "onClose"
>) {
  const toggleLabel = compact ? "Rādīt vietu sarakstu" : "Rādīt karti";
  return (
    <header className={styles.header}>
      <h2>
        {mode === "foot" ? <Footprints size={21} /> : <Car size={21} />}
        15 min
      </h2>
      <div className={styles.actions}>
        {result && (
          <button
            className={styles.mapToggle}
            aria-label={toggleLabel}
            title={toggleLabel}
            aria-expanded={!compact}
            onClick={() => onCompactChange(!compact)}
          >
            {compact ? <List size={18} /> : <MapIcon size={18} />}
          </button>
        )}
        <button aria-label="Aizvērt 15 minūšu skatu" onClick={onClose}>
          <X size={18} />
        </button>
      </div>
    </header>
  );
}

/** Sidebar panel of what is reachable within the chosen minutes. */
export default function MapWalkPanel({
  origin,
  minutes,
  mode,
  result,
  busy,
  error,
  selected,
  picking,
  compact,
  onMinutesChange,
  onModeChange,
  onPickingChange,
  onCompactChange,
  onRetry,
  onClose,
  children,
}: WalkPanelProps) {
  return (
    <MapInfoProvider>
      <section
        className={`map-detail-panel ${styles.panel} ${compact && result ? styles.compact : ""}`}
        aria-label="15 min"
      >
        <PanelHeader
          mode={mode}
          result={result}
          compact={compact}
          onCompactChange={onCompactChange}
          onClose={onClose}
        />
        <MapTravelControls
          minutes={minutes}
          mode={mode}
          onMinutesChange={onMinutesChange}
          onModeChange={onModeChange}
        />
        <div className={styles.origin}>
          <button
            aria-pressed={picking}
            onClick={() => onPickingChange(!picking)}
          >
            <MapPin size={15} />
            {picking ? "Atzīmē sākumu kartē" : "Mainīt sākumpunktu"}
          </button>
          {result && (
            <span>{mode === "foot" ? "~4,8 km/h" : "Bez sastrēgumiem"}</span>
          )}
        </div>
        {result && (
          <div className={styles.compactSummary}>
            <strong>{selected?.title ?? `Vietas ${minutes} minūtēs`}</strong>
            <span>{selected ? travelTime(selected) : totalPlaces(result)}</span>
          </div>
        )}
        <div className={styles.body}>
          {!origin && (
            <p className="map-caption">
              Izvēlies vietu kartē vai vispirms sameklē adresi.
            </p>
          )}
          {busy && <p role="status">Aprēķina sasniedzamos ceļus un vietas…</p>}
          {error && (
            <div role="alert">
              <p>{error}</p>
              <button className="map-source-link" onClick={onRetry}>
                Mēģināt vēlreiz
              </button>
            </div>
          )}
          {children}
          {result && <MapInfoFooter />}
        </div>
      </section>
    </MapInfoProvider>
  );
}
