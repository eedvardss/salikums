"use client";
import type { ReactNode } from "react";
import { ChevronRight } from "lucide-react";
import { Facts, type Fact } from "@design/company-tab-ui";
import tab from "@design/company-tab-ui.module.css";
import { number } from "../lib/format";

export { Stats, TabTitle } from "@design/company-tab-ui";
export { tab };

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
    <section className={tab.block} aria-label={label}>
      <div className={tab.head}>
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
    <span className={tab.chip} data-tone={tone} title={title}>
      {children}
    </span>
  );
}

/** One muted line for "nothing here". */
export function Empty({ children }: { children: ReactNode }) {
  return <p className={tab.empty}>{children}</p>;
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
      <p role="alert" className={tab.empty}>
        {error}{" "}
        {onRetry && (
          <button type="button" onClick={onRetry}>
            Mēģināt vēlreiz
          </button>
        )}
      </p>
    );
  return loading ? (
    <p role="status" className={tab.empty}>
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
      className={tab.more}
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
    <details className={tab.fold}>
      <summary>
        <span>{label}</span>
      </summary>
      <div>
        <Facts facts={facts} />
        {links && <p className={tab.links}>{links}</p>}
      </div>
    </details>
  );
}

/**
 * Every disclaimer, method note and source line of a tab, in one collapsed
 * disclosure at its bottom. Information is moved here, never dropped.
 */
export function AboutData({ children }: { children: ReactNode }) {
  return (
    <details className={tab.about}>
      <summary>
        <span>Par datiem</span>
        <ChevronRight size={14} aria-hidden="true" />
      </summary>
      <div className={tab.aboutBody}>{children}</div>
    </details>
  );
}
