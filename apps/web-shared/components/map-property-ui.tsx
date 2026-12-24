"use client";
import { Fragment, type ReactNode } from "react";
import { ChevronRight, CircleAlert, type LucideIcon } from "lucide-react";
import styles from "@design/map-property-ui.module.css";

export { styles as ui };

/** A property sidebar section: icon, heading and an optional one-line summary. */
export function PropertySection({
  title,
  icon: Icon,
  aside,
  label,
  children,
}: {
  title: string;
  icon?: LucideIcon;
  aside?: ReactNode;
  label?: string;
  children: ReactNode;
}) {
  return (
    <section className={styles.section} aria-label={label ?? title}>
      <header className={styles.head}>
        {Icon && <Icon className={styles.icon} aria-hidden="true" />}
        <h2>{title}</h2>
        {aside && <span className={styles.aside}>{aside}</span>}
      </header>
      {children}
    </section>
  );
}

type Stat = {
  label: string;
  value: ReactNode;
  unit?: string;
  hint?: ReactNode;
};

/** The numbers a section is opened for, side by side at the top tier. */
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

/** Label / value rows. `strong` rows carry the number a person came for. */
export function Rows({
  rows,
}: {
  rows: {
    label: ReactNode;
    value: ReactNode;
    strong?: boolean;
    sub?: boolean;
    wide?: boolean;
  }[];
}) {
  if (!rows.length) return null;
  return (
    <dl className={styles.rows}>
      {rows.map((row, index) => (
        <div
          key={index}
          className={
            [
              row.strong && styles.strong,
              row.sub && styles.sub,
              row.wide && styles.wide,
            ]
              .filter(Boolean)
              .join(" ") || undefined
          }
        >
          <dt>{row.label}</dt>
          <dd>{row.value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Stacked small-label details for the body of an expanded row. */
export function Detail({
  rows,
}: {
  rows: { label: string; value: ReactNode }[];
}) {
  const shown = rows.filter((row) => row.value);
  if (!shown.length) return null;
  return (
    <dl className={styles.detail}>
      {shown.map((row, index) => (
        <Fragment key={index}>
          <div>
            <dt>{row.label}</dt>
            <dd>{row.value}</dd>
          </div>
        </Fragment>
      ))}
    </dl>
  );
}

/**
 * One source in "Avoti un aprēķini": publisher and dataset link, data date, publication
 * date and licence, always in the same order.
 */
export function SourceLine({
  name,
  url,
  licence,
  dataDate,
  publishedDate,
  note,
}: {
  name: string;
  url?: string | null;
  licence?: string | null;
  /** Latest data the dataset holds ("dati līdz"). */
  dataDate?: string | null;
  /** When the publisher released this version. */
  publishedDate?: string | null;
  note?: ReactNode;
}) {
  return (
    <p>
      {url ? (
        <a href={url} target="_blank" rel="noreferrer">
          {name} ↗
        </a>
      ) : (
        name
      )}
      {dataDate && <> · dati {dataDate}</>}
      {publishedDate && <> · publicēti {publishedDate}</>}
      {licence && <> · {licence}</>}
      {note && <> · {note}</>}
    </p>
  );
}

/**
 * The layers-panel row as a disclosure. The lead is the row's own `icon` (amber when
 * `severity` is 2, a real restriction), else the warning icon for severity 2, else a quiet
 * dot; `lead={false}` drops it.
 */
export function Disclosure({
  title,
  hint,
  value,
  severity,
  icon: Icon,
  lead = true,
  quiet,
  open,
  children,
}: {
  title: ReactNode;
  hint?: ReactNode;
  value?: ReactNode;
  severity?: 0 | 1 | 2;
  icon?: LucideIcon;
  lead?: boolean;
  quiet?: boolean;
  open?: boolean;
  children: ReactNode;
}) {
  const Lead = Icon ?? (severity === 2 ? CircleAlert : null);
  return (
    <details
      className={`${styles.row}${quiet ? ` ${styles.quiet}` : ""}`}
      data-severity={severity}
      open={open}
    >
      <summary>
        {lead &&
          (Lead ? (
            <Lead aria-hidden="true" />
          ) : (
            <span className={styles.lead} aria-hidden="true" />
          ))}
        <span className={styles.text}>
          <span>{title}</span>
          {hint && <small>{hint}</small>}
        </span>
        {value && <span className={styles.value}>{value}</span>}
        <ChevronRight className={styles.chevron} aria-hidden="true" />
      </summary>
      <div className={styles.body}>{children}</div>
    </details>
  );
}
