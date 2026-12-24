import type { ReactNode } from "react";
import Link from "next/link";
import styles from "./record-list.module.css";

/** Records as rows with hairlines between them. */
export function RecordList({ children }: { children: ReactNode }) {
  return <ul className={styles.list}>{children}</ul>;
}

/** One record: its name, a short fact on the right and details below. */
export function RecordRow({
  title,
  href,
  aside,
  children,
  rowProps,
}: {
  title: ReactNode;
  /** The record's own page. */
  href?: string | false | null;
  aside?: ReactNode;
  children?: ReactNode;
  /** From `useMarkedRow`, where the arrow keys walk the list. */
  rowProps?: object;
}) {
  return (
    <li {...rowProps}>
      <div className={styles.line}>
        <h3>{href ? <Link href={href}>{title}</Link> : title}</h3>
        {aside && <div className={styles.aside}>{aside}</div>}
      </div>
      {children && <div className={styles.details}>{children}</div>}
    </li>
  );
}
