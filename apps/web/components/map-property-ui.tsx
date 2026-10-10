"use client";
import { Fragment, type ReactNode } from "react";
import { ChevronRight, CircleAlert } from "lucide-react";
import { openInfoTopic } from "./map-info";
import styles from "./map-property-ui.module.css";

export { styles as ui };

/** A property sidebar section: quiet heading, optional one-line summary, "avots ↓". */
export function PropertySection({
  title,
  aside,
  anchor,
  label,
  children,
}: {
  title: string;
  aside?: ReactNode;
  /** Id of the footer topic that holds this section's sources. */
  anchor?: string;
  label?: string;
  children: ReactNode;
}) {
  return (
    <section className={styles.section} aria-label={label ?? title}>
      <header className={styles.head}>
        <h2>{title}</h2>
        {aside && <span className={styles.aside}>{aside}</span>}
        {anchor && (
          <a
            className={styles.source}
            href={`#src-${anchor}`}
            onClick={(event) => {
              event.preventDefault();
              openInfoTopic(anchor);
            }}
          >
            avots ↓
          </a>
        )}
      </header>
      {children}
    </section>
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
 * The layers-panel row as a disclosure. `severity` 2 gets the amber warning icon (a real
 * restriction); anything else gets a quiet dot, or no lead at all with `lead={false}`.
 */
export function Disclosure({
  title,
  hint,
  value,
  severity,
  lead = true,
  quiet,
  open,
  children,
}: {
  title: ReactNode;
  hint?: ReactNode;
  value?: ReactNode;
  severity?: 0 | 1 | 2;
  lead?: boolean;
  quiet?: boolean;
  open?: boolean;
  children: ReactNode;
}) {
  return (
    <details
      className={`${styles.row}${quiet ? ` ${styles.quiet}` : ""}`}
      data-severity={severity}
      open={open}
    >
      <summary>
        {lead &&
          (severity === 2 ? (
            <CircleAlert aria-hidden="true" />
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
