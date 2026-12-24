"use client";
import { useEffect, useState, type ReactNode } from "react";
import { ChevronRight } from "lucide-react";
import { number } from "@shared/lib/format";
import styles from "@/components/company-tab-ui.module.css";

export { styles as tab };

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

/** A titled block with an optional muted aside on the right. */
export function Block({
  title,
  aside,
  label,
  children,
}: {
  title: ReactNode;
  aside?: ReactNode;
  label?: string;
  children: ReactNode;
}) {
  return (
    <section className={styles.block} aria-label={label}>
      <div className={styles.head}>
        <h3>{title}</h3>
        {aside && <span>{aside}</span>}
      </div>
      {children}
    </section>
  );
}

export function Chip({
  tone,
  children,
  title,
}: {
  tone?: "ok" | "warn" | "alert" | "quiet";
  children: ReactNode;
  title?: string;
}) {
  return (
    <span className={styles.chip} data-tone={tone} title={title}>
      {children}
    </span>
  );
}

/** One muted line for "nothing here". */
export function Empty({ children }: { children: ReactNode }) {
  return <p className={styles.empty}>{children}</p>;
}

/** Loading and failure lines, with a retry. */
export function Status({
  error,
  loading,
  onRetry,
}: {
  error?: string;
  loading?: string;
  onRetry?: () => void;
}) {
  if (error)
    return (
      <p role="alert" className={styles.empty}>
        {error}{" "}
        {onRetry && (
          <button type="button" onClick={onRetry}>
            Mēģināt vēlreiz
          </button>
        )}
      </p>
    );
  return loading ? (
    <p role="status" className={styles.empty}>
      {loading}
    </p>
  ) : null;
}

/** "Rādīt vēl · 12": reveals the next rows of a list that is already loaded. */
export function More({
  left,
  onClick,
  busy,
  label,
}: {
  left: number;
  onClick: () => void;
  busy?: boolean;
  /** Replaces "Rādīt vēl", e.g. a retry after a failed load. */
  label?: string;
}) {
  if (left <= 0 && !label) return null;
  return (
    <button
      type="button"
      className={styles.more}
      disabled={busy}
      onClick={onClick}
    >
      {busy ? "Ielādē…" : (label ?? <>Rādīt vēl · {number(left)}</>)}
    </button>
  );
}

/** A row's own details: a quiet text button that opens a muted label / value list. */
export function Fold({
  label = "Detaļas",
  facts,
  links,
  inline,
}: {
  label?: string;
  facts: [string, ReactNode][];
  links?: ReactNode;
  /** Sits in a flex line of muted text instead of under it. */
  inline?: boolean;
}) {
  const shown = facts.filter(([, value]) => value);
  if (!shown.length && !links) return null;
  return (
    <details className={`${styles.fold}${inline ? ` ${styles.inline}` : ""}`}>
      <summary>
        <span>{label}</span>
      </summary>
      <dl className={styles.facts}>
        {shown.map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {links && <p className={styles.links}>{links}</p>}
    </details>
  );
}

/**
 * One JSON request per tab, with a retry; a failure carries `failure` as its
 * message. Data and errors belong to their URL: a new URL shows nothing until
 * its own response arrives, and replies to an earlier URL are ignored.
 */
export function useFetched<T>(url: string, failure: string) {
  const [data, setData] = useState<{ url: string; value: T } | null>(null);
  const [error, setError] = useState<{ url: string; message: string } | null>(
    null,
  );
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    setError(null);
    fetch(url, { signal: abort.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error(failure);
        return (await response.json()) as T;
      })
      .then((value) => {
        if (!abort.signal.aborted) setData({ url, value });
      })
      .catch(() => {
        if (!abort.signal.aborted) setError({ url, message: failure });
      });
    return () => abort.abort();
  }, [url, failure, attempt]);
  return {
    data: data?.url === url ? data.value : null,
    error: error?.url === url ? error.message : "",
    retry: () => setAttempt((n) => n + 1),
  };
}

/** How many rows of a long list are visible: a first page, then steps on request. */
export function useReveal(first = 8, step = 20) {
  const [count, setCount] = useState(first);
  return { count, more: () => setCount((value) => value + step) };
}

/**
 * Every disclaimer, method note and source line of a tab, in one collapsed
 * disclosure at its bottom. Information is moved here, never dropped.
 */
export function AboutData({ children }: { children: ReactNode }) {
  return (
    <details className={styles.about}>
      <summary>
        <span className={styles.aboutLabel}>Par datiem</span>
        <ChevronRight className={styles.chevron} aria-hidden="true" />
      </summary>
      <div className={styles.aboutBody}>{children}</div>
    </details>
  );
}
