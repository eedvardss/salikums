"use client";
import { useState } from "react";
import { panelOpenAfterToggle } from "@shared/lib/map-sidebar-view";
import type { useMapMeasure } from "./use-map-measure";
import type { useMapTimeMachine } from "./use-map-time-machine";
import type { useMapWalk } from "./use-map-walk";

type Walk = Pick<
  ReturnType<typeof useMapWalk>,
  "open" | "setOpen" | "activate"
>;
type Measure = Pick<
  ReturnType<typeof useMapMeasure>,
  "mode" | "setMode" | "stop"
>;
type History = Pick<
  ReturnType<typeof useMapTimeMachine>,
  "camera" | "open" | "close" | "dismiss"
>;

/**
 * Which tool the right pane shows (sources, measuring, the 15-minute view or
 * the time machine) and the toolbar's toggles. Opening one
 * closes the others; a panel hidden behind search or history reopens.
 */
export function useMapSidebarPanels({
  walk,
  measure,
  history,
  searchOpen,
  closeSearch,
}: {
  walk: Walk;
  measure: Measure;
  history: History;
  searchOpen: boolean;
  closeSearch: () => void;
}) {
  const [sourcesOpen, setSourcesOpen] = useState(false);
  const historyOpen = !!history.camera;
  const covered = { search: searchOpen, history: historyOpen };

  function closeAll() {
    closeSearch();
    walk.setOpen(false);
    setSourcesOpen(false);
    measure.stop();
  }

  function openHistory() {
    closeSearch();
    void history.open();
  }

  return {
    sourcesOpen,
    setSourcesOpen,
    openHistory,
    toggleHistory() {
      if (historyOpen) history.close();
      else openHistory();
    },
    toggleMeasure() {
      const open = panelOpenAfterToggle(!!measure.mode, covered);
      history.dismiss();
      closeAll();
      measure.setMode(open ? (measure.mode ?? "distance") : null);
    },
    toggleWalk(origin: [number, number] | undefined) {
      const open = panelOpenAfterToggle(walk.open, covered);
      history.dismiss();
      closeAll();
      if (open) walk.activate(origin);
    },
    toggleSources() {
      const open = panelOpenAfterToggle(sourcesOpen, covered);
      history.dismiss();
      closeAll();
      setSourcesOpen(open);
    },
    showSources() {
      setSourcesOpen(true);
    },
  };
}
