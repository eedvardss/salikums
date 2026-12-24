"use client";
import {
  createContext,
  useContext,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import SiteLinks from "../site/site-links";
import { walkRows } from "./marked-row";
import styles from "./workbench.module.css";

type Pane = "rail" | "work" | "side";

type WorkbenchState = {
  /** Brings a pane forward where only one fits (phones). */
  show: (pane: Pane) => void;
  /** On middle widths the preview takes the rail's place while it is on. */
  previewOn: boolean;
  togglePreview?: () => void;
  /** A record heading above the panes already names the page. */
  hasLead: boolean;
};

const WorkbenchContext = createContext<WorkbenchState>({
  show: () => {},
  previewOn: false,
  hasLead: false,
});

export const useWorkbench = () => useContext(WorkbenchContext);

/** Up to the panes' top when the page is scrolled past it; never down. */
function scrollBackTo(panes: HTMLElement | null) {
  if (panes && panes.getBoundingClientRect().top < 0)
    panes.scrollIntoView({ block: "start", behavior: "instant" });
}

/**
 * The page frame: choices on the left, the work in the middle and, where it
 * helps, details on the right. Phones show one pane at a time, by tabs.
 */
export default function Workbench({
  lead,
  rail,
  railLabel,
  children,
  workLabel,
  side,
  sideLabel = "Priekšskatījums",
  preview = false,
  initialPane = "work",
  workKey,
  wide = false,
}: {
  /** Full-width heading of a record, above the panes. */
  lead?: ReactNode;
  rail: ReactNode;
  railLabel: string;
  children: ReactNode;
  /** The middle pane's name on the phone tabs. */
  workLabel: string;
  side?: ReactNode;
  sideLabel?: string;
  /**
   * The right pane previews the marked row: switched on by a button on middle
   * widths and left out on phones, where a row simply opens.
   */
  preview?: boolean;
  initialPane?: Pane;
  /** Names what the middle pane holds; a new one comes forward and starts at its top. */
  workKey?: string;
  /** The work needs the side pane's room too (it stays a tab on phones). */
  wide?: boolean;
}) {
  const panes = useRef<HTMLDivElement>(null);
  const [pane, setPane] = useState<Pane>(initialPane);
  const [previewOn, setPreviewOn] = useState(false);
  const state = useMemo(
    () => ({
      show: (next: Pane) => {
        setPane(next);
        scrollBackTo(panes.current);
      },
      previewOn,
      togglePreview:
        side && preview ? () => setPreviewOn((on) => !on) : undefined,
      hasLead: Boolean(lead),
    }),
    [previewOn, side, preview, lead],
  );
  const shownKey = useRef(workKey);
  useLayoutEffect(() => {
    if (shownKey.current === workKey) return;
    shownKey.current = workKey;
    state.show("work");
  }, [workKey, state]);
  const tabs: [Pane, string][] = [
    ["rail", railLabel],
    ["work", workLabel],
    ...(side && !preview ? [["side", sideLabel] as [Pane, string]] : []),
  ];
  return (
    <WorkbenchContext value={state}>
      <main id="main" className={styles.frame}>
        {lead}
        <div className={styles.tabs} role="group" aria-label="Lapas rūtis">
          {tabs.map(([key, label]) => (
            <button
              key={key}
              type="button"
              aria-pressed={key === pane}
              onClick={() => state.show(key)}
            >
              {label}
            </button>
          ))}
        </div>
        <div
          ref={panes}
          className={styles.panes}
          data-wide={wide || undefined}
          data-pane={pane}
          data-side={side ? (preview ? "preview" : "facts") : undefined}
          data-preview-on={previewOn || undefined}
          onKeyDown={walkRows}
        >
          <aside className={styles.rail} aria-label={railLabel}>
            <div className={styles.railContent}>
              {rail}
              <SiteLinks className={styles.siteLinks} />
            </div>
          </aside>
          <div className={styles.work}>{children}</div>
          {side && (
            <aside className={styles.side} aria-label={sideLabel}>
              <div className={styles.sideContent}>{side}</div>
            </aside>
          )}
        </div>
      </main>
    </WorkbenchContext>
  );
}
