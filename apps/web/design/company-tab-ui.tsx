import type { ReactNode } from "react";
import styles from "./company-tab-ui.module.css";

/** The tab's heading. Counts and stamps do not belong here: key numbers go in `Stats`. */
export function TabTitle({
  id,
  children,
  actions,
}: {
  id?: string;
  children: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="section-title">
      <h2 id={id}>{children}</h2>
      {actions}
    </div>
  );
}

type Stat = {
  label: string;
  value: ReactNode;
  unit?: string;
  hint?: ReactNode;
};

/** The numbers a tab is opened for, side by side at the top tier. */
export function Stats({
  items,
}: {
  items: (Stat | null | false | undefined)[];
}) {
  const shown = items.filter(Boolean) as Stat[];
  if (!shown.length) return null;
  return (
    <dl className={styles.stats}>
      {shown.map((item) => (
        <div key={item.label}>
          <dt>{item.label}</dt>
          <dd>
            <strong>{item.value}</strong>
            {item.unit && <span>{item.unit}</span>}
          </dd>
          {item.hint && <dd className={styles.hint}>{item.hint}</dd>}
        </div>
      ))}
    </dl>
  );
}

export type Fact = [label: string, value: ReactNode];

/** Muted labels and values that flow in lines; facts without a value are left out. */
export function Facts({ facts }: { facts: Fact[] }) {
  return (
    <dl className={styles.facts}>
      {facts
        .filter(([, value]) => value)
        .map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
    </dl>
  );
}

// Used by pages outside the company profile.
export { useFetched } from "@shared/components/use-fetched";
