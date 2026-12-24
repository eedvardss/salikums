import type { ReactNode } from "react";
import { AboutData, TabTitle } from "@shared/components/company-tab-ui";
import styles from "./network.module.css";

/** The relationship graph's class names; both groups of controls and both notices look alike. */
export const classes: Record<string, string> = {
  ...styles,
  camera: styles.group,
  error: styles.notice,
};

export const colours = {
  link: "var(--line-strong)",
  personLink: "var(--line)",
  selectedLink: "var(--ink)",
  /** The far-out view's plain cards. */
  root: "var(--ink)",
  company: "var(--line)",
  person: "var(--paper)",
  outline: "var(--line-strong)",
};

/** What is listed and how many there are. */
export function Counted({ label, count }: { label: string; count: number }) {
  return (
    <>
      {label}, {count}
    </>
  );
}

/** Above the graph: its title and the choice to include people. */
export function NetworkHeader({ checkbox }: { checkbox: ReactNode }) {
  return (
    <TabTitle
      actions={
        <label className={styles.option}>
          {checkbox}
          Rādīt personas
        </label>
      }
    >
      Saistības
    </TabTitle>
  );
}

/** How to read the graph, on request. */
export { AboutData as NetworkNotes };
