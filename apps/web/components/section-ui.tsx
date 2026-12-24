"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";
import { Search } from "lucide-react";
import { number } from "@shared/lib/format";
import styles from "./section.module.css";

export type SectionTab = { href: string; label: string; current: boolean };

/** Section title, an optional one-line purpose and the view tabs. */
export function SectionHeader({
  title,
  label,
  tabs,
  children,
}: {
  title: string;
  label: string;
  tabs: SectionTab[];
  children?: ReactNode;
}) {
  return (
    <header className={styles.head}>
      <h1>{title}</h1>
      {children && <p>{children}</p>}
      <nav className={styles.tabs} aria-label={label}>
        {tabs.map((tab) => (
          <Link
            key={tab.href}
            href={tab.href}
            aria-current={tab.current ? "page" : undefined}
            scroll={false}
          >
            {tab.label}
          </Link>
        ))}
      </nav>
    </header>
  );
}

/** Rail + main grid; the rail stacks above the results on narrow screens. */
export function SectionLayout({
  rail,
  children,
}: {
  rail: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className={styles.layout}>
      <aside className={styles.rail} aria-label="Atlase">
        {rail}
      </aside>
      <div className={styles.main}>{children}</div>
    </div>
  );
}

export function RailSearch({
  label,
  placeholder,
  value,
  onChange,
  onSubmit,
  submitLabel,
}: {
  label: string;
  placeholder: string;
  value: string;
  onChange: (value: string) => void;
  /** Search on submit (Enter or the arrow) instead of while typing. */
  onSubmit?: () => void;
  submitLabel?: string;
}) {
  const field = (
    <>
      <Search size={16} aria-hidden="true" />
      <input
        type="search"
        aria-label={label}
        placeholder={placeholder}
        maxLength={200}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </>
  );
  return onSubmit ? (
    <form
      className={styles.search}
      role="search"
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
    >
      {field}
      <button type="submit" aria-label={submitLabel || "Meklēt"}>
        <Search size={15} aria-hidden="true" />
      </button>
    </form>
  ) : (
    <div className={styles.search} role="search">
      {field}
    </div>
  );
}

export type FacetOption = {
  value: string;
  label: string;
  count?: number | null;
  title?: string;
};

/** One filter: a pressed-button list with counts; `limit` folds a long list. */
export function Facet({
  title,
  options,
  value,
  onChange,
  limit,
  moreLabel,
}: {
  title: string;
  options: FacetOption[];
  value: string;
  onChange: (value: string) => void;
  limit?: number;
  moreLabel?: string;
}) {
  const [open, setOpen] = useState(false);
  const selectedIndex = options.findIndex((o) => o.value === value);
  const folded = limit && !open && options.length > limit + 1;
  const shown = folded
    ? options.filter((_, i) => i < limit || i === selectedIndex)
    : options;
  const id = `facet-${title.replace(/\s+/g, "-").toLowerCase()}`;
  return (
    <section className={styles.facet} aria-labelledby={id}>
      <h2 id={id}>{title}</h2>
      <ul>
        {shown.map((option) => (
          <li key={option.value}>
            <button
              type="button"
              aria-pressed={option.value === value}
              title={option.title}
              disabled={option.count === 0 && option.value !== value}
              onClick={() => onChange(option.value)}
            >
              <span>{option.label}</span>
              {option.count != null && (
                <span className={styles.count}>{number(option.count)}</span>
              )}
            </button>
          </li>
        ))}
      </ul>
      {limit && options.length > limit + 1 && (
        <button
          type="button"
          className={styles.more}
          aria-expanded={open}
          onClick={() => setOpen((v) => !v)}
        >
          {open ? "Rādīt mazāk" : moreLabel || `Visas (${options.length})`}
        </button>
      )}
    </section>
  );
}

/** What the list is narrowed to (a company, a project), with a way out. */
export function RailContext({
  title,
  children,
  clearLabel,
  onClear,
}: {
  title: string;
  children: ReactNode;
  clearLabel: string;
  onClear: () => void;
}) {
  return (
    <div className={styles.context}>
      <strong>{title}</strong>
      {children}
      <button type="button" onClick={onClear}>
        {clearLabel}
      </button>
    </div>
  );
}

/** Related views and official sources at the foot of the rail. */
export function RailLinks({ children }: { children: ReactNode }) {
  return (
    <nav className={styles.links} aria-label="Saistītie skati">
      {children}
    </nav>
  );
}

/** A sticky day heading and its rows. */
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
    <section className={styles.day}>
      <h2 className={styles.dayHead}>
        {heading}
        {aside && <span>{aside}</span>}
      </h2>
      <ul className={styles.ledger}>{children}</ul>
    </section>
  );
}

export { styles as sectionStyles };
