"use client";
import MapHoverSurface from "./map-hover-surface";
import MapLayerPanel from "./map-layer-panel";
import MapMeasurePanel from "./map-measure-panel";
import { MapSearchBox, MapSearchResults } from "./map-search";
import MapSelectionContext from "./map-selection-context";
import MapSourcesPanel from "./map-sources-panel";
import MapTools from "./map-tools";
import { useHistorySidebarTop } from "./use-history-sidebar-top";
import { useMapHeaderOffset } from "./use-map-header-offset";
import { useMapSidebarScroll } from "./use-map-sidebar-scroll";
import {
  ExplorerCanvas,
  ExplorerFocus,
  ExplorerNotices,
} from "@shared/components/map-explorer-parts";
import { MapInfoProvider } from "@shared/components/map-info";
import MapWalkPanel from "@shared/components/map-walk-panel";
import { useMapExplorer } from "@shared/components/use-map-explorer";
import { sidebarView } from "@shared/lib/map-sidebar-view";

/** Wide screens open the layer panel at first, unless the URL opens the 15-minute view. */
const layersOpenAtFirst = () =>
  typeof window !== "undefined" &&
  window.innerWidth > 800 &&
  !new URLSearchParams(window.location.search).has("walk");

/** The map page: canvas, search and tool sidebar, and the panels they open. */
export default function MapExplorer() {
  const explorer = useMapExplorer({ layersOpenAtFirst });
  const { root, ready, search, layers, walk, measure, panels, history } =
    explorer;
  const { layersOpen, sourcesOpen } = panels;
  const chosen = explorer.selection.selection;
  useMapHeaderOffset(root);
  useHistorySidebarTop(root, !!history.camera);
  const sidebar = useMapSidebarScroll(
    sidebarView(
      {
        walk: walk.open,
        layers: layersOpen,
        sources: sourcesOpen,
        measure: !!measure.mode,
      },
      chosen,
      explorer.place,
    ),
    search.open,
  );

  return (
    <MapInfoProvider>
      <main
        id="main"
        className={`map-page map-page--framed${history.camera ? " map-page--history" : ""}`}
        ref={root}
        aria-label="Latvijas adreses un uzņēmumi kartē"
      >
        <h1 className="sr-only">Karte</h1>
        <ExplorerCanvas explorer={explorer} />
        <ExplorerNotices
          explorer={explorer}
          layerError={layersOpen ? "" : layers.error}
        />
        {search.open && (
          <button
            className="map-search-backdrop"
            aria-label="Aizvērt meklēšanas rezultātus"
            onClick={search.close}
          />
        )}
        <MapHoverSurface
          className="map-command-panel"
          data-searching={search.open || undefined}
          itemSelector=".map-search-types > button, .map-tools > button:not(:disabled)"
          hideOffItems
        >
          <MapSearchBox search={search} onSubmit={explorer.submitSearch} />
          <MapTools
            historyOpen={!!history.camera}
            layersOpen={layersOpen}
            measureMode={measure.mode}
            walkOpen={walk.open}
            sourcesOpen={sourcesOpen}
            ready={ready}
            onLayers={panels.toggleLayers}
            onMeasure={panels.toggleMeasure}
            onWalk={explorer.toggleWalk}
            onHistory={panels.toggleHistory}
            onSources={panels.toggleSources}
          />
          {!history.camera && chosen && panels.anyOpen && !search.open && (
            <MapSelectionContext
              selection={chosen}
              detail={explorer.selection.detail}
              onClick={panels.closeAll}
            />
          )}
          <div className="map-sidebar-body">
            {search.open && (
              <MapSearchResults
                results={search.results}
                onChoose={explorer.choose}
              />
            )}
            <div
              className="map-history-sidebar"
              ref={explorer.setHistorySidebar}
              hidden={!history.camera}
              inert={search.open}
            />
            <div
              className="map-sidebar-content"
              hidden={!!history.camera}
              ref={sidebar.ref}
              inert={search.open}
              onScroll={sidebar.onScroll}
            >
              {layersOpen && <MapLayerPanel explorer={explorer} />}
              {walk.open && <MapWalkPanel walk={walk} />}
              {measure.mode && <MapMeasurePanel measure={measure} />}
              <ExplorerFocus explorer={explorer} />
              {sourcesOpen && (
                <MapSourcesPanel vectorCadastre={explorer.vectorCadastre} />
              )}
            </div>
          </div>
        </MapHoverSurface>
        {!history.camera &&
          (sourcesOpen || (!layersOpen && !explorer.focused)) && (
            <button
              className="map-about"
              aria-expanded={sourcesOpen}
              onClick={panels.toggleSources}
            >
              Dati un avoti
            </button>
          )}
      </main>
    </MapInfoProvider>
  );
}
