import type { ReactNode } from "react";
import { Car, Footprints, List, Map as MapIcon, X } from "lucide-react";
import type { MapWalk } from "@shared/components/use-map-walk";
import styles from "./map-walk.module.css";

/** The 15-minute panel and its header; on phones the header folds the list away. */
export function WalkFrame({
  walk: { mode, result, compact, setCompact, setOpen },
  children,
}: {
  walk: MapWalk;
  children: ReactNode;
}) {
  const toggleLabel = compact ? "Rādīt vietu sarakstu" : "Rādīt karti";
  return (
    <section
      className={`map-detail-panel ${styles.panel} ${compact && result ? styles.compact : ""}`}
      aria-label="15 min"
    >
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
              onClick={() => setCompact(!compact)}
            >
              {compact ? <List size={18} /> : <MapIcon size={18} />}
            </button>
          )}
          <button
            aria-label="Aizvērt 15 minūšu skatu"
            onClick={() => setOpen(false)}
          >
            <X size={18} />
          </button>
        </div>
      </header>
      {children}
    </section>
  );
}

/** What the coloured roads on the map mean. */
export function WalkNetworkNote({ minutes }: { minutes: number }) {
  return (
    <p className={styles.networkNote}>
      Zaļie ceļi — sasniedzami {minutes} minūtēs. Izvēlies vietu, lai redzētu
      ceļu līdz tai.
    </p>
  );
}
