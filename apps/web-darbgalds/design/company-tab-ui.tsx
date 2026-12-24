"use client";
import { useEffect, useState, type ReactNode } from "react";
import { ChevronRight } from "lucide-react";
import { number } from "@shared/lib/format";
import Facts, { type Fact } from "@/components/facts";
import Figures from "@/components/figures";
import PaneHeader from "@/components/workbench/pane-header";
import styles from "@/components/company-tab-ui.module.css";

export { styles as tab };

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

/** A row's own details: a quiet text button that opens a label / value list. */
export function Fold({
  label = "Detaļas",
  facts,
  links,
}: {
  label?: string;
  facts: Fact[];
  links?: ReactNode;
}) {
  if (!facts.some(([, value]) => value) && !links) return null;
  return (
    <details className={styles.fold}>
      <summary>{label}</summary>
      <div>
        <Facts facts={facts} />
        {links && <p className={styles.links}>{links}</p>}
      </div>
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
        Par datiem
        <ChevronRight size={14} aria-hidden="true" />
      </summary>
      <div className={styles.aboutBody}>{children}</div>
    </details>
  );
}
