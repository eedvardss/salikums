import type { ReactNode } from "react";
import Figures from "@/components/figures";
import PaneHeader from "@/components/workbench/pane-header";
import styles from "./company-tab-ui.module.css";

export { default as Facts, type Fact } from "@/components/facts";

/** The topic's heading. Counts and stamps do not belong here: key numbers go in `Stats`. */
export function TabTitle({
  id,
  children,
  meta,
  actions,
}: {
  id?: string;
  children: ReactNode;
  meta?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className={styles.title}>
      <PaneHeader id={id} title={children} meta={meta}>
        {actions}
      </PaneHeader>
    </div>
  );
}

type Stat = {
  label: string;
  value: ReactNode;
  unit?: string;
  hint?: ReactNode;
};

/** The numbers a topic is opened for, side by side. */
export function Stats({
  items,
}: {
  items: (Stat | null | false | undefined)[];
}) {
  const shown = items.filter(Boolean) as Stat[];
  if (!shown.length) return null;
  return (
    <div className={styles.stats}>
      <Figures
        figures={shown.map(({ label, value, unit, hint }) => ({
          label,
          value: unit ? (
            <>
              {value} {unit}
            </>
          ) : (
            value
          ),
          note: hint,
        }))}
      />
    </div>
  );
}

// Used by pages outside the company profile.
export { useFetched } from "@shared/components/use-fetched";
