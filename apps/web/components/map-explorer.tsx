"use client";
import { useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import type { MapMouseEvent } from "maplibre-gl";
import MapFocusPanel from "./map-focus-panel";
import MapHoverSurface from "./map-hover-surface";
import { MapInfoProvider } from "./map-info";
import MapLayerPanel, { type LayerData } from "./map-layer-panel";
import {
  isSearchQuery,
  MapSearchBox,
  MapSearchResults,
  searchSelection,
  useMapSearch,
  type SearchItem,
  type SearchKind,
} from "./map-search";
import MapSelectionContext from "./map-selection-context";
import MapSourcesPanel from "./map-sources-panel";
import MapTools from "./map-tools";
import { useMapBaseLayers } from "./use-map-base-layers";
import { useMapGeorigaBuildings } from "./use-map-georiga-buildings";
import { useMapHeaderOffset } from "./use-map-header-offset";
import { useMapHighlights } from "./use-map-highlights";
import { useMapInspection } from "./use-map-inspection";
import { useMapInstance, useMapInstanceMount } from "./use-map-instance";
import { useMapLayerSettings } from "./use-map-layer-settings";
import { useMapMeasure } from "./use-map-measure";
import { useMapPreload } from "./use-map-preload";
import { useMapPrices } from "./use-map-prices";
import { useMapReality } from "./use-map-reality";
import { useMapSelection } from "./use-map-selection";
import { useMapSidebarPanels } from "./use-map-sidebar-panels";
import { useMapSidebarScroll } from "./use-map-sidebar-scroll";
import {
  useInternetSpeedFocus,
  usePointLayers,
  useVectorCadastre,
  useVectorOverlays,
} from "./use-map-sources";
import { useMapTimeMachine } from "./use-map-time-machine";
import { useMapUrlSync } from "./use-map-url-sync";
import { useMapWalk } from "./use-map-walk";
import { routeExplorerClick } from "@/lib/map-explorer-click";
import { RELIEF_KIND } from "@/lib/map-georiga-3d";
import type { PropertyFeature } from "@/lib/map-property-context";
import { prefetchReality } from "@/lib/map-reality";
import { sidebarView } from "@/lib/map-sidebar-view";
import { readMapUrl } from "@/lib/map-url-state";

const MapTimeMachine = dynamic(() => import("./map-time-machine"), {
  ssr: false,
});

type Place = { lng: number; lat: number };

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

  const [kind, setKind] = useState<SearchKind>(
    restored.selection?.kind ?? "address",
  );
  const [query, setQuery] = useState("");
  const [searchActive, setSearchActive] = useState(false);
  const searchOpen = searchActive && isSearchQuery(query);
  const search = useMapSearch(query, kind);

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
  const reality = useMapReality(
    map,
    photo && buildings3d && buildingModel === "auto",
  );
  const georiga = useMapGeorigaBuildings(
    map,
    buildings3d ? buildingModel : "auto",
  );
  const cadastre = useVectorCadastre(
    map,
    { parcels, buildings },
    !measure.mode,
  );
  const vector = useVectorOverlays(map, overlays);
  useInternetSpeedFocus(map, !!overlays.internetSlowOnly);
  const points = usePointLayers(
    map,
    overlays,
    vector.installed,
    viewRevision,
    instance.readiness,
  );
  useMapPreload(map, {
    overlays,
    vectorOverlays: vector.installed,
    parcels,
    buildings,
    photo,
    viewRevision,
  });
  const history = useMapTimeMachine(map, root);
  const panels = useMapSidebarPanels({
    walk,
    measure,
    history,
    searchOpen,
    closeSearch: () => setSearchActive(false),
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
    const next = searchSelection(kind, item);
    if (!next) return;
    inspection.clear();
    setPropertyFeature(null);
    selection.select(next);
    setQuery("");
    setSearchActive(false);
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
          setSearchActive(false);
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
    georigaCoverage: georiga.coverage,
    realityCoverage: reality.covered,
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
    searchOpen,
  );

  const layerData: LayerData = {
    status: reliefMissing
      ? {
          ...points.status,
          [RELIEF_KIND]: "Reljefa modelis šajā serverī vēl nav sagatavots.",
        }
      : points.status,
    communityMetadata: points.communityMetadata,
    mobilityMetadata: points.mobilityMetadata,
    parcelMetadata: points.parcelMetadata,
    vectorOverlays: vector.installed,
    vectorMetadata: vector.metadata,
    vectorChecked: vector.checked,
  };
  const walkOrigin: [number, number] | undefined = place
    ? [place.lng, place.lat]
    : detail?.map_point
      ? [detail.map_point.longitude, detail.map_point.latitude]
      : undefined;
  const mapError = instance.error;
  const layerError = layers.error;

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
        {!ready && !mapError && (
          <div className="map-loading" role="status">
            Ielādē karti…
          </div>
        )}
        {(mapError || (layerError && !layersOpen)) && (
          <div className="map-notice" role="alert">
            {mapError || layerError}
          </div>
        )}
        {searchOpen && (
          <button
            className="map-search-backdrop"
            aria-label="Aizvērt meklēšanas rezultātus"
            onClick={() => setSearchActive(false)}
          />
        )}
        <MapHoverSurface
          className="map-command-panel"
          data-searching={searchOpen || undefined}
          itemSelector=".map-search-types > button, .map-tools > button:not(:disabled)"
          hideOffItems
        >
          <MapSearchBox
            kind={kind}
            query={query}
            onKindChange={setKind}
            onQueryChange={setQuery}
            onActiveChange={setSearchActive}
            onSubmit={() => {
              if (searchOpen && search.items[0]) choose(search.items[0]);
              else setSearchActive(true);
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
          {!history.camera && chosen && panels.anyOpen && !searchOpen && (
            <MapSelectionContext
              selection={chosen}
              detail={detail}
              onClick={panels.closeAll}
            />
          )}
          <div className="map-sidebar-body">
            {searchOpen && (
              <MapSearchResults
                items={search.items}
                searching={search.searching}
                error={search.error}
                onChoose={choose}
              />
            )}
            <div
              className="map-history-sidebar"
              ref={setHistorySidebar}
              hidden={!history.camera}
              inert={searchOpen}
            />
            <div
              className="map-sidebar-content"
              hidden={!!history.camera}
              ref={sidebar.ref}
              inert={searchOpen}
              onScroll={sidebar.onScroll}
            >
              {layersOpen && (
                <MapLayerPanel
                  map={map}
                  zoom={zoom}
                  photo={photo}
                  buildings3d={buildings3d}
                  parcels={parcels}
                  buildings={buildings}
                  overlays={overlays}
                  query={layers.query}
                  error={layerError}
                  realityStatus={reality.status}
                  buildingModel={buildingModel}
                  buildingsStatus={georiga.status}
                  onBuildingModelChange={layers.setBuildingModel}
                  priceControl={prices.control}
                  data={layerData}
                  canClear={layers.anyOn || prices.enabled}
                  onPhotoChange={layers.changePhoto}
                  onBuildings3dChange={layers.setBuildings3d}
                  onParcelsChange={layers.changeParcels}
                  onBuildingsChange={layers.changeBuildings}
                  onOverlaysChange={layers.changeOverlays}
                  onQueryChange={layers.setQuery}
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
