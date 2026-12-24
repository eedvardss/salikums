"use client";
import dynamic from "next/dynamic";
import MapFocusPanel from "./map-focus-panel";
import type { MapExplorerState } from "./use-map-explorer";

const MapTimeMachine = dynamic(() => import("./map-time-machine"), {
  ssr: false,
});

type Props = { explorer: MapExplorerState };

/** Loading and error messages over the canvas. */
export function ExplorerNotices({
  explorer,
  layerError,
}: Props & {
  /** Empty while the layer panel itself shows the error. */
  layerError: string;
}) {
  const { ready, mapError } = explorer;
  return (
    <>
      {!ready && !mapError && (
        <div className="map-loading" role="status">
          Ielādē karti…
        </div>
      )}
      {(mapError || layerError) && (
        <div className="map-notice" role="alert">
          {mapError || layerError}
        </div>
      )}
    </>
  );
}

/** The map canvas; the time machine covers it while open. */
export function ExplorerCanvas({ explorer }: Props) {
  const { canvas, history, historySidebar } = explorer;
  return (
    <>
      <div
        ref={canvas}
        className="map-canvas"
        inert={!!history.camera}
        aria-hidden={history.camera ? true : undefined}
      />
      {history.camera && historySidebar && (
        <MapTimeMachine
          initialCamera={history.camera}
          sidebar={historySidebar}
          onClose={history.close}
        />
      )}
    </>
  );
}

/** What the user searched or clicked; an open tool covers it. */
export function ExplorerFocus({ explorer }: Props) {
  return (
    <MapFocusPanel
      place={explorer.place}
      selection={explorer.selection}
      inspection={explorer.inspection}
      data={explorer.layerData}
      hidden={explorer.panels.anyOpen}
      propertySelected={explorer.propertySelected}
      onClosePlace={explorer.closePlace}
      onCloseInspection={explorer.closeInspection}
      onOpenHistory={explorer.panels.openHistory}
      onPropertyChange={explorer.setPropertyFeature}
    />
  );
}
