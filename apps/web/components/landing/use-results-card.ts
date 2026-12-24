import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { RecentCompany } from "@shared/lib/recent-companies";
import { useReveal } from "./use-reveal";

/** Matches the results card's max height in landing.module.css. */
const RESULTS_MAX_HEIGHT = 460;

/**
 * One card under the search: recently viewed companies while the field is
 * empty, results while typing. Its content swaps in place.
 */
export function useResultsCard(typing: boolean, recentItems: RecentCompany[]) {
  const results = useReveal(typing);
  const recentShown = !typing && recentItems.length > 0;
  // Clearing the history collapses the card; keep its last rows while it does.
  const recent = useReveal(recentShown);
  const lastRecent = useRef<RecentCompany[]>([]);
  if (recentItems.length) lastRecent.current = recentItems;
  const view: CardView = !typing && recent.mounted ? "recent" : "results";
  // Typing from the recent card keeps the field where it is; only an empty
  // homepage lifts the search toward the top.
  const [anchored, setAnchored] = useState(false);
  const recentWasShown = useRef(false);
  useEffect(() => {
    if (!typing) setAnchored(false);
    else if (recentWasShown.current) setAnchored(true);
  }, [typing]);
  useEffect(() => {
    recentWasShown.current = recentShown;
  });
  const height = useCardHeight(view, anchored);
  return {
    view,
    recentRows: lastRecent.current,
    anchored,
    /** The search has moved to the top to make room for results. */
    lifted: results.shown && !anchored,
    mounted: results.mounted || view === "recent",
    resultsMounted: results.mounted,
    shown:
      results.shown ||
      recentShown ||
      // Hold the card open while typing swaps recent rows for results.
      (typing && recent.mounted),
    ...height,
  };
}
type CardView = "recent" | "results";

/**
 * The card's height follows its content in the recent view and the fixed
 * results height otherwise, and animates between the two: CSS cannot
 * transition to `auto`, so the recent content is measured.
 */
function useCardHeight(view: CardView, anchored: boolean) {
  const inner = useRef<HTMLDivElement>(null);
  const [height, setHeight] = useState<number | null>(null);
  // Typing from the recent card never makes the card shorter than it was.
  const recentHeight = useRef(0);
  // The first size is applied directly; later changes animate.
  const [animate, setAnimate] = useState(false);
  useLayoutEffect(() => {
    if (view !== "recent") return setHeight(null);
    const content = inner.current;
    if (!content) return;
    const measure = () => {
      recentHeight.current = content.offsetHeight;
      setHeight(content.offsetHeight);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(content);
    return () => observer.disconnect();
  }, [view]);
  useEffect(() => {
    const frame = requestAnimationFrame(() => setAnimate(true));
    return () => cancelAnimationFrame(frame);
  }, []);
  return {
    inner,
    style:
      height != null
        ? { height }
        : anchored && recentHeight.current
          ? { minHeight: Math.min(RESULTS_MAX_HEIGHT, recentHeight.current) }
          : undefined,
    animate,
  };
}
