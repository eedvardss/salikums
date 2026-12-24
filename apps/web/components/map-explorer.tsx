"use client";
import { useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import type { MapMouseEvent } from "maplibre-gl";
import MapFocusPanel from "@shared/components/map-focus-panel";
import MapHoverSurface from "./map-hover-surface";
import { MapInfoProvider } from "@shared/components/map-info";
import MapLayerPanel from "./map-layer-panel";
import {
  MapSearchBox,
  MapSearchResults,
  searchSelection,
  useMapSearch,
  type SearchItem,
} from "./map-search";
import MapSelectionContext from "./map-selection-context";
import MapSourcesPanel from "./map-sources-panel";
import MapTools from "./map-tools";
import { useMapBaseLayers } from "@shared/components/use-map-base-layers";
import { useMapHeaderOffset } from "./use-map-header-offset";
import { useMapHighlights } from "./use-map-highlights";
import { useMapInspection } from "@shared/components/use-map-inspection";
import {
  useMapInstance,
  useMapInstanceMount,
} from "@shared/components/use-map-instance";
import { useMapLayerSettings } from "@shared/components/use-map-layer-settings";
import {
  layerDataOf,
  useMapLayerSources,
} from "@shared/components/use-map-layer-sources";
import { useMapMeasure } from "./use-map-measure";
import { useMapPrices } from "./use-map-prices";
import { useMapSelection } from "@design/use-map-selection";
import { useMapSidebarPanels } from "./use-map-sidebar-panels";
import { useMapSidebarScroll } from "./use-map-sidebar-scroll";
import { useMapTimeMachine } from "./use-map-time-machine";
import { useMapUrlSync } from "./use-map-url-sync";
import { useMapWalk } from "./use-map-walk";
import { routeExplorerClick } from "@shared/lib/map-explorer-click";
import { RELIEF_KIND } from "@shared/lib/map-georiga-3d";
import type { PropertyFeature } from "@shared/lib/map-property-context";
import { prefetchReality } from "@shared/lib/map-reality";
import { sidebarView } from "@shared/lib/map-sidebar-view";
import { readMapUrl } from "@shared/lib/map-url-state";

const MapTimeMachine = dynamic(() => import("./map-time-machine"), {
  ssr: false,
});

type Place = { lng: number; lat: number };

function MapNotices({
  ready,
  mapError,
  layerError,
}: {
  ready: boolean;
  mapError: string;
  layerError: string;
}) {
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

/** The map page: canvas, search and tool sidebar, and the panels they open. */
export default function MapExplorer() {
  const canvas = useRef<HTMLDivElement>(null);
  const root = useRef<HTMLElement>(null);
  const [restored] = useState(() =>
    readMapUrl(typeof window === "undefined" ? "" : window.location.search),
  );
  const instance = useMapInstance();
  const { map, ready } = instance;
  const [zoom, setZoom] = useState(restored.camera.zoom);
  const [viewRevision, setViewRevision] = useState(0);

  const search = useMapSearch(restored.selection?.kind ?? "address");
  const layers = useMapLayerSettings(restored);
  const { photo, parcels, buildings, buildings3d, buildingModel, overlays } =
    layers;
  const [place, setPlace] = useState<Place | null>(null);
  const [propertyFeature, setPropertyFeature] =
    useState<PropertyFeature | null>(null);
  const inspection = useMapInspection();
  const [historySidebar, setHistorySidebar] = useState<HTMLDivElement | null>(
    null,
  );

  // These hooks are called before the map is created below, so their cleanup
  // runs while the map still exists when the explorer unmounts.
  const selection = useMapSelection(
    map,
    root,
    restored.selection,
    restored.hasCamera,
  );
  const walk = useMapWalk(map);
  const measure = useMapMeasure(map);
  const prices = useMapPrices(map);
  const sources = useMapLayerSources(map, layers, {
    cadastreHover: !measure.mode,
    viewRevision,
    readiness: instance.readiness,
  });
  const { cadastre, vector } = sources;
  const history = useMapTimeMachine(map, root);
  const panels = useMapSidebarPanels({
    walk,
    measure,
    history,
    searchOpen: search.open,
    closeSearch: search.close,
  });
  const { layersOpen, sourcesOpen, setLayersOpen, setSourcesOpen } = panels;

  const chosen = selection.selection;
  const detail = selection.detail;
  const saveView = useMapUrlSync(
    instance.mapRef,
    ready,
    {
      walk: walk.open ? { origin: walk.origin } : null,
      selection: chosen,
      photo,
      parcels,
      buildings,
      buildings3d,
      buildingModel,
      overlays,
    },
    setZoom,
  );

  function choose(item: SearchItem) {
    const next = searchSelection(search.kind, item);
    if (!next) return;
    inspection.clear();
    setPropertyFeature(null);
    selection.select(next);
    search.setQuery("");
    search.close();
    measure.stop();
  }

  function handleMapClick(event: MapMouseEvent) {
    const closeLayerPanels = () => {
      setLayersOpen(false);
      setSourcesOpen(false);
    };
    routeExplorerClick(
      event,
      {
        walkOpen: walk.open,
        measuring: !!measure.mode,
        parcels,
        buildings,
        overlays,
      },
      {
        measure: measure.handleClick,
        reset: () => {
          inspection.clear();
          setPropertyFeature(null);
          search.close();
        },
        closePlace: () => setPlace(null),
        openPlace: (next) => {
          setPlace(next);
          selection.select(null);
          closeLayerPanels();
        },
        inspect: (rasterKinds, clicked) => {
          closeLayerPanels();
          selection.select(null);
          void inspection.inspect(
            event,
            rasterKinds,
            clicked,
            vector.installed,
          );
        },
      },
    );
  }

  useMapInstanceMount(instance, canvas, root, restored, layers.setError, {
    click: handleMapClick,
    moveEnd: () => {
      saveView();
      setViewRevision((previous) => previous + 1);
    },
    remove: inspection.cancel,
  });
  useMapHeaderOffset(root);

  useEffect(() => {
    if (cadastre.checked && vector.checked) instance.readiness?.sourcesReady();
  }, [cadastre.checked, vector.checked, instance.readiness]);

  useEffect(() => {
    if (photo) prefetchReality();
  }, [photo]);

  useEffect(() => {
    if (!chosen) return;
    setPlace(null);
    walk.setOpen(false);
    setLayersOpen(false);
    setSourcesOpen(false);
  }, [chosen, walk.setOpen]);

  useMapHighlights(map, place, propertyFeature);
  const { reliefMissing } = useMapBaseLayers(map, {
    photo,
    buildings3d,
    buildingModel,
    relief: !!overlays[RELIEF_KIND],
    georigaCoverage: sources.georiga.coverage,
    realityCoverage: sources.reality.covered,
  });
  const sidebar = useMapSidebarScroll(
    sidebarView(
      {
        walk: walk.open,
        layers: layersOpen,
        sources: sourcesOpen,
        measure: !!measure.mode,
      },
      chosen,
      place,
    ),
    search.open,
  );

  const layerData = layerDataOf(sources, reliefMissing);
  const walkOrigin: [number, number] | undefined = place
    ? [place.lng, place.lat]
    : detail?.map_point
      ? [detail.map_point.longitude, detail.map_point.latitude]
      : undefined;

  return (
    <MapInfoProvider>
      <main
        id="main"
        className={`map-page map-page--framed${history.camera ? " map-page--history" : ""}`}
        ref={root}
        aria-label="Latvijas adreses un uzņēmumi kartē"
      >
        <h1 className="sr-only">Karte</h1>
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
        <MapNotices
          ready={ready}
          mapError={instance.error}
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
          <MapSearchBox
            kind={search.kind}
            query={search.query}
            onKindChange={search.setKind}
            onQueryChange={search.setQuery}
            onActiveChange={search.setActive}
            onSubmit={() => {
              const [bestMatch] = search.results.items;
              if (search.open && bestMatch) choose(bestMatch);
              else search.setActive(true);
            }}
          />
          <MapTools
            historyOpen={!!history.camera}
            layersOpen={layersOpen}
            measureMode={measure.mode}
            walkOpen={walk.open}
            sourcesOpen={sourcesOpen}
            ready={ready}
            onLayers={panels.toggleLayers}
            onMeasure={panels.toggleMeasure}
            onWalk={() => panels.toggleWalk(walkOrigin)}
            onHistory={panels.toggleHistory}
            onSources={panels.toggleSources}
          />
          {!history.camera && chosen && panels.anyOpen && !search.open && (
            <MapSelectionContext
              selection={chosen}
              detail={detail}
              onClick={panels.closeAll}
            />
          )}
          <div className="map-sidebar-body">
            {search.open && (
              <MapSearchResults
                items={search.results.items}
                searching={search.results.searching}
                error={search.results.error}
                onChoose={choose}
              />
            )}
            <div
              className="map-history-sidebar"
              ref={setHistorySidebar}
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
              {layersOpen && (
                <MapLayerPanel
                  map={map}
                  zoom={zoom}
                  data={layerData}
                  settings={layers}
                  realityStatus={sources.reality.status}
                  buildingsStatus={sources.georiga.status}
                  priceControl={prices.control}
                  canClear={layers.anyOn || prices.enabled}
                  onClear={() => {
                    layers.clear();
                    inspection.clearDetails();
                    prices.clear();
                  }}
                  onShowSources={panels.showSources}
                />
              )}
              {walk.panel}
              {measure.panel}
              <MapFocusPanel
                place={place}
                selection={selection}
                inspection={inspection}
                data={layerData}
                hidden={panels.anyOpen}
                propertySelected={!!propertyFeature}
                onClosePlace={() => setPlace(null)}
                onCloseInspection={() => {
                  inspection.clear();
                  setPropertyFeature(null);
                  setPlace(null);
                }}
                onOpenHistory={panels.openHistory}
                onPropertyChange={setPropertyFeature}
              />
              {sourcesOpen && (
                <MapSourcesPanel vectorCadastre={cadastre.vector} />
              )}
            </div>
          </div>
        </MapHoverSurface>
        {!history.camera &&
          (sourcesOpen ||
            (!layersOpen && !chosen && !place && !inspection.shown)) && (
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
