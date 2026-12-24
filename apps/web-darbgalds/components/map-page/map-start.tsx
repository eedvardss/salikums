import PaneHeader from "../workbench/pane-header";
import type { MapTool } from "./map-tools";
import styles from "./map-start.module.css";

/** The right pane before anything is picked: what a click gives and the tools. */
export default function MapStart({ tools }: { tools: MapTool[] }) {
  return (
    <>
      <PaneHeader level={2} title="Izvēlies vietu" />
      <p className={styles.hint}>
        Pietuvini karti un klikšķini uz zemes vai ēkas, vai atrodi adresi. Šeit
        parādīsies zemes vienība, ēkas, plānojums, riski un darījumi.
      </p>
      <h3 className={styles.heading}>Rīki</h3>
      <ul className={styles.tools}>
        {tools.map(({ label, purpose, icon: Icon, disabled, toggle }) => (
          <li key={label}>
            <button type="button" disabled={disabled} onClick={toggle}>
              <Icon size={18} aria-hidden="true" />
              <span>
                {label}
                <small>{purpose}</small>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}
