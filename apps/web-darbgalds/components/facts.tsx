import type { ReactNode } from "react";
import styles from "./facts.module.css";

export type Fact = [label: string, value: ReactNode];

/** Labels and values in two aligned columns; facts without a value are left out. */
export default function Facts({ facts }: { facts: Fact[] }) {
  const known = facts.filter(([, value]) => value != null && value !== "");
  if (!known.length) return null;
  return (
    <dl className={styles.facts}>
      {known.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}
