"use client";
import { Footprints, History, Info, Layers, Ruler } from "lucide-react";
import MapHoverSurface from "./map-hover-surface";

/** The explorer's tool buttons: layers, measuring, 15 minutes, time machine and sources. */
export default function MapTools({
  historyOpen,
  layersOpen,
  measureMode,
  walkOpen,
  sourcesOpen,
  ready,
  onLayers,
  onMeasure,
  onWalk,
  onHistory,
  onSources,
}: {
  historyOpen: boolean;
  layersOpen: boolean;
  measureMode: string | null;
  walkOpen: boolean;
  sourcesOpen: boolean;
  /** The map is ready, so the time machine can read its view. */
  ready: boolean;
  onLayers: () => void;
  onMeasure: () => void;
  onWalk: () => void;
  onHistory: () => void;
  onSources: () => void;
}) {
  return (
    <MapHoverSurface
      selectionKey={`${historyOpen}:${layersOpen}:${measureMode}:${sourcesOpen}:${walkOpen}`}
      hover={false}
      className="map-tools map-tools--history"
    >
      <button aria-expanded={!historyOpen && layersOpen} onClick={onLayers}>
        <Layers size={17} />
        <span>Slāņi</span>
      </button>
      <button aria-pressed={!historyOpen && !!measureMode} onClick={onMeasure}>
        <Ruler size={17} />
        <span>Mērīt</span>
      </button>
      <button aria-pressed={!historyOpen && walkOpen} onClick={onWalk}>
        <Footprints size={17} />
        <span>15 min</span>
      </button>
      <button
        onClick={onHistory}
        aria-label="Laika mašīna"
        aria-pressed={historyOpen}
        title="Laika mašīna — vietas vēsture"
        disabled={!ready}
      >
        <History size={17} />
        <span>Laika mašīna</span>
      </button>
      <button
        className="map-mobile-sources"
        aria-label="Dati un avoti"
        aria-expanded={sourcesOpen}
        onClick={onSources}
      >
        <Info size={17} />
        <span>Avoti</span>
      </button>
    </MapHoverSurface>
  );
}
