"use client";
import {
  createContext,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";
import { ChevronDown, Info } from "lucide-react";
import styles from "./map-info.module.css";
const Context = createContext<{
  target: HTMLDivElement | null;
  setTarget: (node: HTMLDivElement | null) => void;
} | null>(null);
export function MapInfoProvider({ children }: { children: ReactNode }) {
  const [target, setTarget] = useState<HTMLDivElement | null>(null);
  const value = useMemo(() => ({ target, setTarget }), [target]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}
/** Topic slots of the footer, in reading order; items without a slot would never show. */
const ORDERS = [
  10, 11, 12, 14, 15, 16, 18, 20, 22, 24, 25, 26, 28, 30, 35, 39, 40, 45, 50,
  60, 70, 75, 80, 85, 90,
];
/** Opens the footer and scrolls to the topic a section's "avots ↓" link names. */
export function openInfoTopic(anchor: string) {
  const topic = document.getElementById(`src-${anchor}`);
  if (!topic) return;
  for (let node = topic.parentElement; node; node = node.parentElement)
    if (node instanceof HTMLDetailsElement) node.open = true;
  topic.scrollIntoView({ block: "start", behavior: "smooth" });
}
export function MapInfoItem({
  title,
  children,
  order = 50,
  anchor,
}: {
  title: string;
  children: ReactNode;
  order?: number;
  /** Lets a section link here: see `openInfoTopic`. */
  anchor?: string;
}) {
  const context = useContext(Context);
  const [heading, ...description] = title.split(" · ");
  if (!context)
    return (
      <details className={styles.fallback}>
        <summary>{title}</summary>
        {children}
      </details>
    );
  const target = context.target?.querySelector(`[data-info-order="${order}"]`);
  return target
    ? createPortal(
        <section
          className={styles.topic}
          id={anchor ? `src-${anchor}` : undefined}
        >
          <header className={styles.topicHeader}>
            <h3>{heading}</h3>
            {description.length > 0 && <span>{description.join(" · ")}</span>}
          </header>
          <div className={styles.content}>{children}</div>
        </section>,
        target,
      )
    : null;
}
export function MapInfoFooter({
  title = "Par datiem",
  hint = "Avoti, aprēķini un precizitāte",
}: {
  title?: string;
  hint?: string;
}) {
  const context = useContext(Context);
  return (
    <details className={styles.footer}>
      <summary>
        <Info size={15} aria-hidden="true" />
        <span className={styles.label}>
          <strong>{title}</strong>
          <small>{hint}</small>
        </span>
        <ChevronDown className={styles.chevron} size={16} aria-hidden="true" />
      </summary>
      <div ref={context?.setTarget} className={styles.body}>
        {ORDERS.map((order) => (
          <div key={order} data-info-order={order} className={styles.slot} />
        ))}
      </div>
    </details>
  );
}
