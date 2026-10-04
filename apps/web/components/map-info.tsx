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
export function MapInfoItem({
  title,
  children,
  order = 50,
}: {
  title: string;
  children: ReactNode;
  order?: number;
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
        <section className={styles.topic}>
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
export function MapInfoFooter() {
  const context = useContext(Context);
  return (
    <details className={styles.footer}>
      <summary>
        <Info size={15} aria-hidden="true" />
        <span className={styles.label}>
          <strong>Par datiem</strong>
          <small>Avoti, aprēķini un precizitāte</small>
        </span>
        <ChevronDown className={styles.chevron} size={16} aria-hidden="true" />
      </summary>
      <div ref={context?.setTarget} className={styles.body}>
        {[10, 15, 20, 25, 30, 40, 50, 60, 70, 75, 80].map((order) => (
          <div key={order} data-info-order={order} className={styles.slot} />
        ))}
      </div>
    </details>
  );
}
