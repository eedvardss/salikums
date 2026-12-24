"use client";
import { useLayoutEffect, type RefObject } from "react";

/** While the time machine is open, its sidebar starts below the search and tool panel. */
export function useHistorySidebarTop(
  root: RefObject<HTMLElement | null>,
  open: boolean,
) {
  useLayoutEffect(() => {
    const page = root.current;
    const panel = page?.querySelector<HTMLElement>(".map-command-panel");
    if (!open || !page || !panel) return;
    const size = () =>
      page.style.setProperty(
        "--history-panel-bottom",
        `${panel.offsetTop + panel.offsetHeight + 12}px`,
      );
    const observer = new ResizeObserver(size);
    observer.observe(panel);
    size();
    return () => observer.disconnect();
  }, [root, open]);
}
