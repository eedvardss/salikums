"use client";
import Link from "next/link";
import { useEffect, useId, useState, type ReactNode } from "react";
import { ArrowUpRight } from "lucide-react";
import { number } from "@shared/lib/format";
import { onPlainClick } from "@shared/lib/plain-click";
import { useWorkbench } from "./workbench";
import styles from "./rail.module.css";

/** A titled block of the rail; without a title only a gap sets it apart. */
export function RailGroup({
  title,
  children,
}: {
  title?: string;
  children: ReactNode;
}) {
  return (
    <section className={styles.group}>
      {title && <h2>{title}</h2>}
      {children}
    </section>
  );
}

type RailNavLink = {
  href: string;
  label: string;
  current?: boolean;
  count?: number | null;
  /** Opens the link's content in place; the address still works on its own. */
  onOpen?: () => void;
};

/** Pages reached from here; the open one is marked. */
export function RailNav({
  title,
  links,
}: {
  title: string;
  links: RailNavLink[];
}) {
  const id = useId();
  return (
    <nav className={styles.group} aria-labelledby={id}>
      <h2 id={id}>{title}</h2>
      {links.map(({ href, label, current, count, onOpen }) => (
        <Link
          key={href}
          href={href}
          className={styles.item}
          aria-current={current ? "page" : undefined}
          onClick={onOpen && ((event) => onPlainClick(event, onOpen))}
        >
          <span>{label}</span>
          {count != null && <small>{number(count)}</small>}
        </Link>
      ))}
    </nav>
  );
}

/** One link of a rail block, to another site or page. */
export function RailLink({
  href,
  children,
}: {
  href: string;
  children: ReactNode;
}) {
  return href.startsWith("/") ? (
    <Link href={href} className={styles.item}>
      {children}
    </Link>
  ) : (
    <a href={href} className={styles.item} target="_blank" rel="noreferrer">
      {children}
      <ArrowUpRight size={14} aria-hidden="true" />
    </a>
  );
}

export type RailOption = {
  value: string;
  label: string;
  count?: number | null;
  title?: string;
};

/**
 * What a choice in the rail does: "filter" narrows the list, its first option
 * being no filter at all; "view" picks what the page shows; "entry" is the
 * page's own menu, where the chosen option is the rail's one yellow line.
 */
type RailChoiceKind = "filter" | "view" | "entry";

/** One choice out of a list, with counts; `limit` folds a long list. */
export function RailChoice({
  title,
  options,
  value,
  onChange,
  limit,
  kind = "filter",
}: {
  title: string;
  options: RailOption[];
  value: string;
  onChange: (value: string) => void;
  limit?: number;
  kind?: RailChoiceKind;
}) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const folds = !!limit && options.length > limit + 1;
  const shown =
    folds && !open
      ? options.filter((o, index) => index < limit || o.value === value)
      : options;
  return (
    <section className={styles.group} aria-labelledby={id}>
      <h2 id={id}>{title}</h2>
      {shown.map((option) => (
        <button
          key={option.value}
          type="button"
          className={styles.item}
          aria-pressed={option.value === value}
          data-kind={kind}
          data-unfiltered={
            (kind === "filter" && option === options[0]) || undefined
          }
          title={option.title}
          disabled={option.count === 0 && option.value !== value}
          onClick={() => onChange(option.value)}
        >
          <span>{option.label}</span>
          {option.count != null && <small>{number(option.count)}</small>}
        </button>
      ))}
      {folds && (
        <button
          type="button"
          className={styles.more}
          aria-expanded={open}
          onClick={() => setOpen(!open)}
        >
          {open ? "Rādīt mazāk" : `Rādīt visas (${options.length - 1})`}
        </button>
      )}
    </section>
  );
}

/** The parts of one record; choosing one brings it forward on phones too. */
export function RailSections({
  title,
  options,
  value,
  kind = "entry",
  onChange,
}: {
  title: string;
  options: RailOption[];
  value: string;
  /** "view" on a page that is itself an entry of the rail. */
  kind?: RailChoiceKind;
  onChange: (value: string) => void;
}) {
  const { show } = useWorkbench();
  return (
    <RailChoice
      kind={kind}
      title={title}
      options={options}
      value={value}
      onChange={(next) => {
        onChange(next);
        show("work");
      }}
    />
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
    <RailGroup title={title}>
      <div className={styles.context}>{children}</div>
      <button type="button" className={styles.more} onClick={onClear}>
        {clearLabel}
      </button>
    </RailGroup>
  );
}

/** Form fields of a filter, stacked. */
export function RailFields({ children }: { children: ReactNode }) {
  return <div className={styles.fields}>{children}</div>;
}

/** Undo the filters; on phones also the way back to the filtered list. */
export function RailActions({
  onClear,
  results,
}: {
  /** Left out while nothing is filtered. */
  onClear?: () => void;
  /** What the list tab holds now, such as "Rādīt 24 uzņēmumus". */
  results: string;
}) {
  const { show } = useWorkbench();
  return (
    <div className={styles.actions}>
      <button
        type="button"
        className={styles.results}
        onClick={() => show("work")}
      >
        {results}
      </button>
      {onClear && (
        <button type="button" className={styles.clear} onClick={onClear}>
          Notīrīt filtrus
        </button>
      )}
    </div>
  );
}

/** The headings of a long text; the one being read is marked. */
export function RailContents({
  title = "Saturs",
  sections,
}: {
  title?: string;
  sections: { id: string; label: string }[];
}) {
  const { show } = useWorkbench();
  const [current, setCurrent] = useState(sections[0]?.id);
  useEffect(() => {
    function follow() {
      const passed = sections.filter(
        ({ id }) =>
          (document.getElementById(id)?.getBoundingClientRect().top ??
            Infinity) < 160,
      );
      const atEnd =
        window.innerHeight + window.scrollY >=
        document.documentElement.scrollHeight - 4;
      setCurrent((atEnd ? sections : passed).at(-1)?.id ?? sections[0]?.id);
    }
    follow();
    window.addEventListener("scroll", follow, { passive: true });
    return () => window.removeEventListener("scroll", follow);
  }, [sections]);
  return (
    <nav className={styles.group} aria-label={title}>
      <h2>{title}</h2>
      {sections.map(({ id, label }) => (
        <a
          key={id}
          href={`#${id}`}
          className={styles.item}
          aria-current={id === current ? "location" : undefined}
          onClick={() => {
            show("work");
            // The text pane was hidden on phones, so the jump has to wait for it.
            requestAnimationFrame(() =>
              document.getElementById(id)?.scrollIntoView(),
            );
          }}
        >
          <span>{label}</span>
        </a>
      ))}
    </nav>
  );
}
