"use client";
import { useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { Minus, Plus } from "lucide-react";
import HistoryCatalogPanel, {
  useHistoryCatalog,
} from "./map-history-catalog-panel";
import HistoryControls, {
  type HistoryPanel,
  type HistorySide,
} from "./map-history-controls";
import HistoryDivider from "@shared/components/map-history-divider";
import { HistoryAttribution, HistorySources } from "./map-history-sources";
import HistoryTimeline from "@shared/components/map-history-timeline";
import { useMapHistoryComparison } from "@shared/components/use-map-history-comparison";
import {
  HISTORIC_MAPS,
  coversPoint,
  getHistoricMap,
  isLocalMap,
  mapsAt,
} from "@shared/lib/map-history-catalog";
import type { HistoryCamera } from "@shared/lib/map-history-comparison";
import "maplibre-gl/dist/maplibre-gl.css";
import "./map-styles/time-machine-viewer.css";
import "./map-styles/time-machine-catalog.css";
import "./map-styles/time-machine-map-mode.css";
import "./map-styles/time-machine-comparison.css";
import "./map-styles/time-machine-timeline.css";

const COUNTRY_MAP = "91941";
const FIRST_ORTHOPHOTO = "first";

/** Close to a town, start with its own plan; from afar, with a map of the country. */
function openingMap({ center, zoom }: HistoryCamera) {
  if (zoom <= 11) return COUNTRY_MAP;
  const townPlan = HISTORIC_MAPS.find(
    (map) => isLocalMap(map) && coversPoint(map, center),
  );
  return townPlan?.id ?? FIRST_ORTHOPHOTO;
}

function useCloseOnEscape(onClose: () => void) {
  useEffect(() => {
    const closeOnEscape = (event: KeyboardEvent) => {
      if (
        event.key === "Escape" &&
        !event.defaultPrevented &&
        !(event.target instanceof HTMLInputElement)
      ) {
        onClose();
      }
    };
    document.addEventListener("keydown", closeOnEscape);
    return () => document.removeEventListener("keydown", closeOnEscape);
  }, [onClose]);
}

/** Historical maps of the current view, alone or compared side by side. */
export default function TimeMachine({
  initialCamera,
  onClose,
  sidebar,
}: {
  initialCamera: HistoryCamera;
  onClose: () => void;
  sidebar: HTMLElement;
}) {
  useCloseOnEscape(onClose);
  const [left, setLeft] = useState(() => openingMap(initialCamera));
  const [right, setRight] = useState("photo");
  const leftMap = getHistoricMap(left)!;
  const rightMap = getHistoricMap(right)!;
  const [compare, setCompare] = useState(true);
  const [split, setSplit] = useState(50);
  const [dragging, setDragging] = useState(false);
  const [panel, setPanel] = useState<HistoryPanel>(null);
  const [catalogSide, setCatalogSide] = useState<HistorySide>("left");
  const viewer = useMapHistoryComparison(initialCamera, leftMap, rightMap);
  const { center, status, error } = viewer;
  const catalog = useHistoryCatalog(center);
  // Only maps that cover this view (and the current choices) are offered.
  const offeredMaps = useMemo(
    () => mapsAt(center, [left, right]),
    [center, left, right],
  );
  const timelineMaps = useMemo(() => mapsAt(center, [left]), [center, left]);

  function choose(id: string, side: HistorySide) {
    viewer.showCoverage(getHistoricMap(id)!);
    if (side === "left") setLeft(id);
    else setRight(id);
  }
  const targetSide = compare ? catalogSide : "left";

  return (
    <section
      aria-label="Laika mašīna"
      data-dragging={dragging || undefined}
      className={`tm-preview tm-integrated${compare ? "" : " tm-single"}`}
    >
      {createPortal(
        <HistoryControls
          compare={compare}
          left={left}
          right={right}
          maps={offeredMaps}
          panel={panel}
          onCompareChange={setCompare}
          onChoose={choose}
          onPanelChange={setPanel}
          onClose={onClose}
        />,
        sidebar,
      )}
      <div className="tm-map" ref={viewer.frame}>
        <div className="tm-canvas" ref={viewer.newerHost} />
        <div
          className="tm-old-clip"
          style={{ clipPath: `inset(0 ${compare ? 100 - split : 0}% 0 0)` }}
        >
          <div className="tm-canvas" ref={viewer.olderHost} />
        </div>
        <div className="tm-map-label tm-map-label-left">
          {leftMap.date} · {leftMap.place}
        </div>
        <div aria-hidden={!compare} className="tm-map-label tm-map-label-right">
          {rightMap.date} · {rightMap.place}
        </div>
        {compare && left === right && (
          <div className="tm-same">Abās pusēs izvēlēta viena karte.</div>
        )}
        <HistoryDivider
          frame={viewer.frame}
          compare={compare}
          split={split}
          onSplitChange={setSplit}
          onDraggingChange={setDragging}
        />
        <div className="tm-zoom">
          <button
            disabled={!viewer.ready}
            aria-label="Pietuvināt"
            onClick={viewer.zoomIn}
          >
            <Plus size={19} />
          </button>
          <button
            disabled={!viewer.ready}
            aria-label="Attālināt"
            onClick={viewer.zoomOut}
          >
            <Minus size={19} />
          </button>
        </div>
        {status && !error && (
          <div className="tm-status" role="status">
            {status}
          </div>
        )}
        {error && (
          <div className="tm-error" role="alert">
            {error}
            <button onClick={viewer.retry}>Atkārtot</button>
          </div>
        )}
        {panel === "catalog" &&
          createPortal(
            <HistoryCatalogPanel
              catalog={catalog}
              compare={compare}
              side={catalogSide}
              selected={targetSide === "right" ? right : left}
              onSideChange={setCatalogSide}
              onChoose={(id) => choose(id, targetSide)}
              onClose={() => setPanel(null)}
            />,
            sidebar,
          )}
        {panel === "sources" &&
          createPortal(
            <HistorySources maps={compare ? [leftMap, rightMap] : [leftMap]} />,
            sidebar,
          )}
        <HistoryAttribution
          leftMap={leftMap}
          rightMap={rightMap}
          compare={compare}
        />
      </div>
      <HistoryTimeline
        maps={timelineMaps}
        selected={left}
        onSelect={(id) => choose(id, "left")}
      />
    </section>
  );
}
