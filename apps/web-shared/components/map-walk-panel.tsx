"use client";
import { MapPin } from "lucide-react";
import { WalkFrame } from "@design/map-walk-frame";
import styles from "@design/map-walk.module.css";
import { MapInfoFooter, MapInfoProvider } from "./map-info";
import MapTravelControls from "./map-travel-controls";
import MapWalkResults, { totalPlaces, travelTime } from "./map-walk-results";
import type { MapWalk } from "./use-map-walk";

/** Sidebar panel of what is reachable within the chosen minutes. */
export default function MapWalkPanel({ walk }: { walk: MapWalk }) {
  const { minutes, mode, result, error, selected, picking } = walk;
  return (
    <MapInfoProvider>
      <WalkFrame walk={walk}>
        <MapTravelControls
          minutes={minutes}
          mode={mode}
          onMinutesChange={walk.setMinutes}
          onModeChange={walk.setMode}
        />
        <div className={styles.origin}>
          <button
            type="button"
            className={styles.pick}
            aria-pressed={picking}
            onClick={() => walk.setPicking(!picking)}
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
          {!walk.origin && (
            <p className="map-caption">
              Izvēlies vietu kartē vai vispirms sameklē adresi.
            </p>
          )}
          {walk.busy && (
            <p role="status">Aprēķina sasniedzamos ceļus un vietas…</p>
          )}
          {error && (
            <div role="alert">
              <p>{error}</p>
              <button
                type="button"
                className={styles.retry}
                onClick={walk.retry}
              >
                Mēģināt vēlreiz
              </button>
            </div>
          )}
          {result && <MapWalkResults walk={walk} result={result} />}
          {result && <MapInfoFooter />}
        </div>
      </WalkFrame>
    </MapInfoProvider>
  );
}
