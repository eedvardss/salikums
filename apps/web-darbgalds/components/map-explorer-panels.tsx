"use client";
import dynamic from "next/dynamic";
import MapFocusPanel from "@shared/components/map-focus-panel";
import MapLayerPanel from "./map-layer-panel";
import { MapInfoProvider } from "@shared/components/map-info";
import MapSearch from "./map-search";
import MapSourcesPanel from "./map-sources-panel";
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

/** Address and company search with its matches below the field. */
export function ExplorerSearch({ explorer }: Props) {
  const { search, choose, submitSearch } = explorer;
  return (
    <MapSearch search={search} onChoose={choose} onSubmit={submitSearch} />
  );
}

/** Every layer switch. */
export function ExplorerLayerPanel({ explorer }: Props) {
  const { layers, prices, panels } = explorer;
  return (
    <MapLayerPanel
      map={explorer.map}
      zoom={explorer.zoom}
      data={explorer.layerData}
      settings={layers}
      realityStatus={explorer.realityStatus}
      buildingsStatus={explorer.buildingsStatus}
      priceControl={prices.control}
      pricesOn={prices.enabled}
      canClear={layers.anyOn || prices.enabled}
      onClear={explorer.clearLayers}
      onShowSources={panels.showSources}
    />
  );
}

/** The open tool, or else what the user searched or clicked. */
export function ExplorerToolPanel({
  explorer,
  toolOpen,
}: Props & { toolOpen: boolean }) {
  const { history, walk, measure, panels } = explorer;
  return (
    <MapInfoProvider>
      <div ref={explorer.setHistorySidebar} hidden={!history.camera} />
      <div hidden={!!history.camera}>
        {walk.panel}
        {measure.panel}
        <MapFocusPanel
          place={explorer.place}
          selection={explorer.selection}
          inspection={explorer.inspection}
          data={explorer.layerData}
          hidden={toolOpen}
          propertySelected={explorer.propertySelected}
          onClosePlace={explorer.closePlace}
          onCloseInspection={explorer.closeInspection}
          onOpenHistory={panels.openHistory}
          onPropertyChange={explorer.setPropertyFeature}
        />
        {panels.sourcesOpen && (
          <MapSourcesPanel
            vectorCadastre={explorer.vectorCadastre}
            onClose={panels.toggleSources}
          />
        )}
      </div>
    </MapInfoProvider>
  );
}
