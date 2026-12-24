"use client";
import type { ReactNode } from "react";
import { PanelRight } from "lucide-react";
import { useWorkbench } from "./workbench";
import styles from "./pane-header.module.css";

/** What a pane holds, in one line, with its controls on the right. */
export default function PaneHeader({
  id,
  title,
  meta,
  children,
  level = 1,
}: {
  /** Lets a section be labelled by its heading. */
  id?: string;
  title: ReactNode;
  /** A short fact beside the title, such as the number of results. */
  meta?: ReactNode;
  children?: ReactNode;
  /** 1 leads the pane; it is the page's own title unless a record heading is above. */
  level?: 1 | 2;
}) {
  const { hasLead } = useWorkbench();
  const Heading = level === 1 && !hasLead ? "h1" : "h2";
  return (
    <header className={styles.header} data-level={level}>
      <Heading id={id}>{title}</Heading>
      {meta && (
        <p role="status" className={styles.meta}>
          {meta}
        </p>
      )}
      <div className={styles.actions}>
        {children}
        {level === 1 && <PreviewToggle />}
      </div>
    </header>
  );
}

/** On middle widths, swaps the rail for the preview; hidden elsewhere. */
export function PreviewToggle() {
  const { previewOn, togglePreview } = useWorkbench();
  if (!togglePreview) return null;
  return (
    <button
      type="button"
      className={styles.toggle}
      aria-pressed={previewOn}
      onClick={togglePreview}
    >
      <PanelRight size={16} aria-hidden="true" />
      Priekšskatījums
    </button>
  );
}
