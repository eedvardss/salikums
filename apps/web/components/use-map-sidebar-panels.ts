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

/** Wide screens open the layer panel at first, unless the URL opens the 15-minute view. */
const initiallyShowLayers = () =>
  typeof window !== "undefined" &&
  window.innerWidth > 800 &&
  !new URLSearchParams(window.location.search).has("walk");

/**
 * Which tool panel the sidebar shows (layers, sources, measuring, the
 * 15-minute view or the time machine) and the toolbar's toggles. Opening one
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
  const [layersOpen, setLayersOpen] = useState(initiallyShowLayers);
  const [sourcesOpen, setSourcesOpen] = useState(false);
  const historyOpen = !!history.camera;
  const covered = { search: searchOpen, history: historyOpen };

  function closeAll() {
    closeSearch();
    walk.setOpen(false);
    setLayersOpen(false);
    setSourcesOpen(false);
    measure.stop();
  }

  function openHistory() {
    closeSearch();
    void history.open();
  }

  return {
    layersOpen,
    sourcesOpen,
    setLayersOpen,
    setSourcesOpen,
    /** A tool panel covers the selection or place panel. */
    anyOpen: layersOpen || sourcesOpen || !!measure.mode || walk.open,
    closeAll,
    openHistory,
    toggleHistory() {
      if (historyOpen) history.close();
      else openHistory();
    },
    toggleLayers() {
      const open = panelOpenAfterToggle(layersOpen, covered);
      history.dismiss();
      closeAll();
      setLayersOpen(open);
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
      setLayersOpen(false);
      setSourcesOpen(true);
    },
  };
}
