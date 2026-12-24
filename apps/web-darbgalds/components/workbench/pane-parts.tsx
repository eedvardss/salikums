import type { ReactNode } from "react";
import styles from "./pane-parts.module.css";

/** A line of context under a pane's heading. */
export function PaneNote({ children }: { children: ReactNode }) {
  return <p className={styles.note}>{children}</p>;
}

/** Nothing to list, or it could not be loaded: what happened and what to do. */
export function PaneEmpty({
  title,
  children,
  actions,
  failed = false,
}: {
  title: string;
  children?: ReactNode;
  actions?: ReactNode;
  /** Announced right away. */
  failed?: boolean;
}) {
  return (
    <div className={styles.empty} role={failed ? "alert" : undefined}>
      <h2>{title}</h2>
      {children && <p>{children}</p>}
      {actions && <div>{actions}</div>}
    </div>
  );
}

/** Padding for content that brings none of its own. */
export function PaneBody({ children }: { children: ReactNode }) {
  return <div className={styles.body}>{children}</div>;
}
