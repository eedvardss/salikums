"use client";
import { useEffect, useRef, useState } from "react";
import type { MapMouseEvent } from "maplibre-gl";
import {
  searchSelection,
  useMapSearch,
  type SearchItem,
} from "./use-map-search";
import { useMapBaseLayers } from "./use-map-base-layers";
import { useMapHighlights } from "./use-map-highlights";
import { useMapInspection } from "./use-map-inspection";
import { useMapInstance, useMapInstanceMount } from "./use-map-instance";
import { useMapLayerSettings } from "./use-map-layer-settings";
import { layerDataOf, useMapLayerSources } from "./use-map-layer-sources";
import { useMapMeasure } from "./use-map-measure";
import { useMapPrices } from "./use-map-prices";
import { useMapSelection } from "./use-map-selection";
import { useMapSidebarPanels } from "./use-map-sidebar-panels";
import { useMapTimeMachine } from "./use-map-time-machine";
import { useMapUrlSync } from "./use-map-url-sync";
import { useMapWalk } from "./use-map-walk";
import { routeExplorerClick } from "../lib/map-explorer-click";
import { RELIEF_KIND } from "../lib/map-georiga-3d";
import type { PropertyFeature } from "../lib/map-property-context";
import { prefetchReality } from "../lib/map-reality";
import { readMapUrl } from "../lib/map-url-state";

type Place = { lng: number; lat: number };

/**
 * Everything a map page does, without its layout: the map in `canvas`, the
 * search, layers, tools and what the user picked. A page puts `root` on its
 * outermost element and arranges the parts of `map-explorer-parts.tsx`.
 */
export function useMapExplorer({
  layersOpenAtFirst = () => false,
}: {
  /** For a page whose layer list opens and closes like a tool. */
  layersOpenAtFirst?: () => boolean;
} = {}) {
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
    layersOpenAtFirst,
  });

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
          panels.closeReferences();
        },
        inspect: (rasterKinds, clicked) => {
          panels.closeReferences();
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
    panels.closeReferences();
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
  const layerData = layerDataOf(sources, reliefMissing);
  const walkOrigin: [number, number] | undefined = place
    ? [place.lng, place.lat]
    : detail?.map_point
      ? [detail.map_point.longitude, detail.map_point.latitude]
      : undefined;

  function closeInspection() {
    inspection.clear();
    setPropertyFeature(null);
    setPlace(null);
  }

  return {
    canvas,
    root,
    map,
    ready,
    mapError: instance.error,
    zoom,
    search,
    choose,
    /** Enter in the search box: the best match, or the results list. */
    submitSearch() {
      const [bestMatch] = search.results.items;
      if (search.open && bestMatch) choose(bestMatch);
      else search.setActive(true);
    },
    layers,
    layerData,
    realityStatus: sources.reality.status,
    buildingsStatus: sources.georiga.status,
    vectorCadastre: cadastre.vector,
    prices,
    canClearLayers: layers.anyOn || prices.enabled,
    clearLayers() {
      layers.clear();
      inspection.clearDetails();
      prices.setEnabled(false);
    },
    walk,
    toggleWalk: () => panels.toggleWalk(walkOrigin),
    measure,
    panels,
    history,
    /** Where the time machine renders its controls. */
    historySidebar,
    setHistorySidebar,
    selection,
    inspection,
    place,
    closePlace: () => setPlace(null),
    closeInspection,
    propertySelected: !!propertyFeature,
    setPropertyFeature,
    /** A searched record, a clicked place or found records are on show. */
    focused: !!chosen || !!place || inspection.shown,
  };
}

export type MapExplorerState = ReturnType<typeof useMapExplorer>;
