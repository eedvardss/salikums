import type { ReactNode } from "react";
import Link from "next/link";
import Facts, { type Fact } from "../facts";
import styles from "./ledger.module.css";

/** A day's heading, staying in view, and its records. */
export function DayGroup({
  heading,
  aside,
  children,
}: {
  heading: ReactNode;
  aside?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section>
      <h2 className={styles.dayHead}>
        {heading}
        {aside && <span>{aside}</span>}
      </h2>
      <ul>{children}</ul>
    </section>
  );
}

export type RecordLink = { href: string | null; label: string };

/** One record of a ledger. Its details fold in here where no preview shows them. */
export function LedgerRow({
  title,
  href,
  when,
  meta,
  value,
  details,
  rowProps,
}: {
  title: ReactNode;
  /** The record's page here, or its official publication. */
  href: string | null;
  when?: ReactNode;
  /** Short facts under the title, each its own element. */
  meta?: ReactNode;
  value?: ReactNode;
  details?: { label?: string; facts: Fact[]; links: RecordLink[] };
  rowProps?: object;
}) {
  return (
    <li
      className={when ? `${styles.row} ${styles.dated}` : styles.row}
      {...rowProps}
    >
      {when && <div className={styles.when}>{when}</div>}
      <div>
        <RowTitle href={href}>{title}</RowTitle>
        {meta && <div className={styles.meta}>{meta}</div>}
        {details && (
          <details className={styles.details} data-inline-details>
            <summary>{details.label ?? "Detaļas"}</summary>
            <Facts facts={details.facts} />
            <p className={styles.links}>
              {details.links.map(
                ({ href, label }) =>
                  href && (
                    <a key={label} href={href} target="_blank" rel="noreferrer">
                      {label}
                    </a>
                  ),
              )}
            </p>
          </details>
        )}
      </div>
      {value}
    </li>
  );
}

function RowTitle({
  href,
  children,
}: {
  href: string | null;
  children: ReactNode;
}) {
  if (!href) return <span className={styles.title}>{children}</span>;
  if (href.startsWith("/"))
    return (
      <Link className={styles.title} href={href}>
        {children}
      </Link>
    );
  return (
    <a
      className={styles.title}
      href={href}
      target="_blank"
      rel="noreferrer"
      title="Atveras oficiālajā publikācijā"
    >
      {children}
    </a>
  );
}

/** The row's sum with what it means; a missing one says so. */
export function RowValue({
  children,
  note,
  missing = "Nav norādīta",
}: {
  children: ReactNode;
  note?: ReactNode;
  missing?: string;
}) {
  return children == null ? (
    <div className={styles.value} data-unknown>
      {missing}
    </div>
  ) : (
    <div className={styles.value}>
      {children}
      {note && <small>{note}</small>}
    </div>
  );
}

/** A fact of the row that asks for attention. */
export function RowWarning({ children }: { children: ReactNode }) {
  return <span className={styles.warning}>{children}</span>;
}
