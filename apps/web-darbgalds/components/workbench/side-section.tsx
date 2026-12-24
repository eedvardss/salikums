import type { ReactNode } from "react";
import styles from "./side-section.module.css";

/** A titled part of the right pane. */
export default function SideSection({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <section className={styles.section}>
      <h3>{title}</h3>
      {children}
    </section>
  );
}
