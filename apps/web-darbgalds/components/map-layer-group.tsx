"use client";
import { useState, type ReactNode } from "react";
import { ChevronRight } from "lucide-react";
import { plural } from "@shared/lib/format";
import styles from "./map-layer-group.module.css";

/** One topic of the layer list, folded until it is opened, in use or searched. */
export default function LayerGroup({
  title,
  on,
  forceOpen,
  children,
}: {
  title: string;
  /** How many of its layers are on. */
  on: number;
  forceOpen: boolean;
  children: ReactNode;
}) {
  const [chosen, setChosen] = useState<boolean | null>(null);
  const open = forceOpen || (chosen ?? on > 0);
  return (
    <section className={styles.group}>
      <h3>
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setChosen(!open)}
        >
          <ChevronRight size={16} aria-hidden="true" />
          <span>{title}</span>
          {on > 0 && (
            <small>
              {on} {plural(on, "ieslēgts", "ieslēgti")}
            </small>
          )}
        </button>
      </h3>
      <div className={styles.layers} hidden={!open}>
        {children}
      </div>
    </section>
  );
}
