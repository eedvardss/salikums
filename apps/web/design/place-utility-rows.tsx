import type { ReactNode } from "react";
import { ChevronRight, type LucideIcon } from "lucide-react";
import MapHoverSurface from "@/components/map-hover-surface";
import styles from "./place-utilities.module.css";

/** Tariffs and debts of an address: a quiet heading over rows that open. */
export function UtilitySection({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <section className={styles.section} aria-label={title}>
      <h3>{title}</h3>
      <MapHoverSurface className={styles.rows} itemSelector="summary">
        {children}
      </MapHoverSurface>
    </section>
  );
}

export function UtilityRow({
  icon: Icon,
  title,
  hint,
  children,
}: {
  icon: LucideIcon;
  title: string;
  hint: string;
  children: ReactNode;
}) {
  return (
    <details className={styles.row}>
      <summary>
        <Icon size={17} aria-hidden="true" />
        <span>
          <strong>{title}</strong>
          <small>{hint}</small>
        </span>
        <ChevronRight size={15} aria-hidden="true" />
      </summary>
      <div className={styles.body}>{children}</div>
    </details>
  );
}

export function UtilityFacts({
  rows,
}: {
  rows: { label: string; value: string }[];
}) {
  return (
    <dl>
      {rows.map(({ label, value }) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}
