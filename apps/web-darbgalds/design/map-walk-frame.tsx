import type { ReactNode } from "react";
import MapPanelHeader from "@/components/map-panel-header";
import type { MapWalk } from "@shared/components/use-map-walk";
import styles from "./map-walk.module.css";

/** The 15-minute panel and its header; on phones the header folds the list away. */
export function WalkFrame({
  walk: { result, compact, setCompact, setOpen },
  children,
}: {
  walk: MapWalk;
  children: ReactNode;
}) {
  return (
    <section
      className={`map-tool-panel ${compact && result ? styles.compact : ""}`}
      aria-label="15 minūtes"
    >
      <MapPanelHeader
        title="15 minūtes"
        closeLabel="Aizvērt 15 minūšu skatu"
        onClose={() => setOpen(false)}
      >
        {result && (
          <button
            type="button"
            className={`text-action ${styles.listToggle}`}
            aria-expanded={!compact}
            onClick={() => setCompact(!compact)}
          >
            {compact ? "Rādīt sarakstu" : "Rādīt karti"}
          </button>
        )}
      </MapPanelHeader>
      {children}
    </section>
  );
}

/** What the coloured roads on the map mean. */
export function WalkNetworkNote({ minutes }: { minutes: number }) {
  return (
    <p className="map-caption">
      Zaļganie ceļi kartē — sasniedzami {minutes} minūtēs. Izvēlies vietu, lai
      redzētu ceļu līdz tai.
    </p>
  );
}
