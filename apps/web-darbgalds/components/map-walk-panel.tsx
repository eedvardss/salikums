"use client";
import type { ReactNode } from "react";
import { MapPin } from "lucide-react";
import MapPanelHeader from "./map-panel-header";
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
  result,
  compact,
  onCompactChange,
  onClose,
}: Pick<WalkPanelProps, "result" | "compact" | "onCompactChange" | "onClose">) {
  return (
    <MapPanelHeader
      title="15 minūtes"
      closeLabel="Aizvērt 15 minūšu skatu"
      onClose={onClose}
    >
      {result && (
        <button
          type="button"
          className={`text-action ${styles.listToggle}`}
          aria-expanded={!compact}
          onClick={() => onCompactChange(!compact)}
        >
          {compact ? "Rādīt sarakstu" : "Rādīt karti"}
        </button>
      )}
    </MapPanelHeader>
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
        className={`map-tool-panel ${compact && result ? styles.compact : ""}`}
        aria-label="15 minūtes"
      >
        <PanelHeader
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
            type="button"
            className="button"
            aria-pressed={picking}
            onClick={() => onPickingChange(!picking)}
          >
            <MapPin size={16} aria-hidden="true" />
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
              <button type="button" className="text-button" onClick={onRetry}>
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
