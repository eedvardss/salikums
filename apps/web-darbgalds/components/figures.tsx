import type { ReactNode } from "react";
import styles from "./figures.module.css";

export type Figure = { label: string; value: ReactNode; note?: ReactNode };

/** The few numbers a page opens with; figures without a value are left out. */
export default function Figures({ figures }: { figures: Figure[] }) {
  return (
    <dl className={styles.figures}>
      {figures
        .filter(({ value }) => value != null && value !== "")
        .map(({ label, value, note }) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>
              {value}
              {note && <small>{note}</small>}
            </dd>
          </div>
        ))}
    </dl>
  );
}
