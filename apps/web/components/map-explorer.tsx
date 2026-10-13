"use client";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { onHoverPoint, onHoverShape } from "@/lib/map-hover-point";
import dynamic from "next/dynamic";
import * as maplibregl from "maplibre-gl";
import type {
  GeoJSONSource,
  MapGeoJSONFeature,
  MapMouseEvent,
} from "maplibre-gl";
import {
  ArrowLeft,
  Footprints,
  History,
  Info,
  Layers,
  Ruler,
} from "lucide-react";
import MapHoverSurface from "./map-hover-surface";
import { MapInfoProvider } from "./map-info";
import MapLayerPanel, {
  type LayerData,
  type Overlays,
} from "./map-layer-panel";
import { MapObjectPanel, MapPlacePanel } from "./map-object-panel";
import {
  isSearchQuery,
  MapSearchBox,
  MapSearchResults,
  searchSelection,
  useMapSearch,
  type SearchItem,
  type SearchKind,
} from "./map-search";
import MapSelectionPanel from "./map-selection-panel";
import MapSourcesPanel from "./map-sources-panel";
import { useMapMeasure } from "./use-map-measure";
import { useMapPreload } from "./use-map-preload";
import { useMapPrices } from "./use-map-prices";
import { useMapGeorigaBuildings } from "./use-map-georiga-buildings";
import { useMapReality } from "./use-map-reality";
import { useMapSelection } from "./use-map-selection";
import {
  useInternetSpeedFocus,
  usePointLayers,
  useVectorCadastre,
  useVectorOverlays,
} from "./use-map-sources";
import { useMapTimeMachine } from "./use-map-time-machine";
import { useMapWalk } from "./use-map-walk";
import {
  inspectMapLayer,
  MAP_LAYERS,
  MAP_LAYER_KINDS,
} from "@/lib/map-catalog";
import {
  clickedAggregate,
  clickedFeatures,
  forestStandInspection,
  inspectableLayers,
  pointInspections,
  summaryAnchor,
  type LayerInspections,
} from "@/lib/map-click";
import { settleMapSources } from "@/lib/map-loading";
import type { OverlayInspection } from "@/lib/map-overlays";
import { measureMapReadiness } from "@/lib/map-performance";
import type { PropertyFeature } from "@/lib/map-property-context";
import {
  loadGeoriga3d,
  RELIEF_CONTOUR_LAYERS,
  RELIEF_KIND,
} from "@/lib/map-georiga-3d";
import { coverageFilter, prefetchReality } from "@/lib/map-reality";
import { createTileRetry, recreateSource } from "@/lib/map-retry";
import {
  createExplorerMap,
  installBaseLayers,
  installMapControls,
} from "@/lib/map-setup";
import { mapUrlQuery, readMapUrl } from "@/lib/map-url-state";
import { vectorLayerIds } from "@/lib/map-vector-overlays";

const MapTimeMachine = dynamic(() => import("./map-time-machine"), {
  ssr: false,
});

type Place = { lng: number; lat: number };
const INSPECT_TIMEOUT_MS = 12000;
/** From this zoom a click on the map opens the place analysis. */
const PLACE_ZOOM = 13;
const PRICE_LAYER = "sale-price-cells";
const DEFAULT_HEADER_HEIGHT = 64;

export default function MapExplorer() {
  const canvas = useRef<HTMLDivElement>(null);
  const root = useRef<HTMLElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const readiness = useRef<ReturnType<typeof measureMapReadiness> | null>(null);
  const [restored] = useState(() =>
    readMapUrl(typeof window === "undefined" ? "" : window.location.search),
  );
  const [ready, setReady] = useState(false);
  /** The map, once its style and base layers are installed. */
  const map = ready ? mapRef.current : null;
  const [mapError, setMapError] = useState("");
  const [layerError, setLayerError] = useState("");
  const [zoom, setZoom] = useState(restored.camera.zoom);
  const [viewRevision, setViewRevision] = useState(0);

  const [kind, setKind] = useState<SearchKind>(
    restored.selection?.kind ?? "address",
  );
  const [query, setQuery] = useState("");
  const [searchActive, setSearchActive] = useState(false);
  const searchOpen = searchActive && isSearchQuery(query);
  const search = useMapSearch(query, kind);

  const [layersOpen, setLayersOpen] = useState(
    () =>
      typeof window !== "undefined" &&
      window.innerWidth > 800 &&
      !new URLSearchParams(window.location.search).has("walk"),
  );
  const [sourcesOpen, setSourcesOpen] = useState(false);
  const [layerQuery, setLayerQuery] = useState("");
  const [photo, setPhoto] = useState(restored.photo);
  const [parcels, setParcels] = useState(restored.parcels);
  const [buildings, setBuildings] = useState(restored.buildings);
  const [buildings3d, setBuildings3d] = useState(restored.buildings3d);
  const [buildingModel, setBuildingModel] = useState(restored.buildingModel);
  const [reliefMissing, setReliefMissing] = useState(false);
  const [overlays, setOverlays] = useState<Overlays>(restored.overlays);

  const [place, setPlace] = useState<Place | null>(null);
  const [propertyFeature, setPropertyFeature] =
    useState<PropertyFeature | null>(null);
  const [inspected, setInspected] = useState(false);
  const [details, setDetails] = useState<LayerInspections>({});
  const [inspecting, setInspecting] = useState(false);
  const [inspectError, setInspectError] = useState("");
  const inspectRequest = useRef<AbortController | null>(null);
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
    readiness.current,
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

  const chosen = selection.selection;
  const inspectionShown = inspected || inspecting || !!inspectError;
  const panelsOpen = layersOpen || sourcesOpen || !!measure.mode || walk.open;
  const hasActiveLayers =
    parcels ||
    buildings ||
    buildings3d ||
    prices.enabled ||
    Object.values(overlays).some(Boolean);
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

  function saveView() {
    const m = mapRef.current;
    // Initial resize and teardown can emit moveend before restored state is ready.
    if (!m || !ready) return;
    setZoom(m.getZoom());
    const params = mapUrlQuery(
      {
        camera: {
          center: m.getCenter().toArray(),
          zoom: m.getZoom(),
          bearing: m.getBearing(),
          pitch: m.getPitch(),
        },
        walk: walk.open ? { origin: walk.origin } : null,
        selection: chosen,
        photo,
        parcels,
        buildings,
        buildings3d,
        buildingModel,
        overlays,
      },
      new URLSearchParams(window.location.search),
    );
    const url = `/map?${params}`;
    if (window.location.pathname + window.location.search !== url)
      window.history.replaceState(null, "", url);
  }

  function clearInspection() {
    inspectRequest.current?.abort();
    inspectRequest.current = null;
    setInspected(false);
    setDetails({});
    setInspecting(false);
    setInspectError("");
  }

  function closePanels() {
    setSearchActive(false);
    walk.setOpen(false);
    setLayersOpen(false);
    setSourcesOpen(false);
    measure.stop();
  }

  function toggleSources() {
    history.dismiss();
    closePanels();
    setSourcesOpen(searchOpen || !sourcesOpen);
  }

  function openHistory() {
    setSearchActive(false);
    void history.open();
  }

  function choose(item: SearchItem) {
    const next = searchSelection(kind, item);
    if (!next) return;
    clearInspection();
    setPropertyFeature(null);
    selection.select(next);
    setQuery("");
    setSearchActive(false);
    measure.stop();
  }

  function clearLayers() {
    setParcels(false);
    setBuildings(false);
    setBuildings3d(false);
    setOverlays({});
    setDetails({});
    setLayerError("");
    prices.clear();
  }

  /** Records of the clicked markers, then of every inspectable raster layer. */
  async function inspect(
    event: MapMouseEvent,
    rasterKinds: string[],
    clicked: { points: MapGeoJSONFeature[]; summaries: MapGeoJSONFeature[] },
  ) {
    const m = event.target;
    const abort = new AbortController();
    inspectRequest.current = abort;
    setInspecting(true);
    setInspectError("");
    setInspected(clicked.points.length > 0);
    setDetails(pointInspections(clicked.points));
    const timer = setTimeout(() => abort.abort(), INSPECT_TIMEOUT_MS);
    try {
      const requests: Record<string, Promise<OverlayInspection>> = {};
      for (const kind of rasterKinds) {
        if (kind === "forestStands" && vector.installed.has(kind)) {
          requests[kind] = Promise.resolve(
            forestStandInspection(
              m.queryRenderedFeatures(event.point, {
                layers: vectorLayerIds(kind).filter((id) => !!m.getLayer(id)),
              }),
            ),
          );
          continue;
        }
        const [lng, lat] = summaryAnchor(
          m,
          clicked.summaries,
          kind,
          event.point,
        ) ?? [event.lngLat.lng, event.lngLat.lat];
        requests[kind] = inspectMapLayer(
          kind,
          lng,
          lat,
          abort.signal,
          m.getZoom(),
        );
      }
      const failed = await settleMapSources(
        requests,
        abort.signal,
        (kind, value) => {
          if (inspectRequest.current !== abort) return;
          setInspected(true);
          setDetails((previous) => ({ ...previous, [kind]: value }));
        },
      );
      if (inspectRequest.current === abort && failed.length)
        setInspectError(
          `Neizdevās iegūt datus: ${failed.map((kind) => MAP_LAYERS[kind].label).join(", ")}.`,
        );
    } finally {
      clearTimeout(timer);
      if (inspectRequest.current === abort) setInspecting(false);
    }
  }

  function handleMapClick(event: MapMouseEvent) {
    const m = event.target;
    // The price map's own click handler shows its popup unless told to skip.
    const skipPriceMap = () => {
      (
        event.originalEvent as MouseEvent & { priceMapSkip?: boolean }
      ).priceMapSkip = true;
    };
    if (walk.open) return skipPriceMap();
    if (measure.mode) {
      skipPriceMap();
      return measure.handleClick(event);
    }
    if (parcels || buildings) skipPriceMap();
    else if (
      m.getLayer(PRICE_LAYER) &&
      m.queryRenderedFeatures(event.point, { layers: [PRICE_LAYER] }).length
    )
      return;
    const mapZoom = m.getZoom();
    const rasterKinds = inspectableLayers(overlays, mapZoom);
    const clicked = clickedFeatures(m, event.point, { ...overlays, buildings });
    const cluster = clickedAggregate(
      m,
      [...clicked.points, ...clicked.summaries],
      event.point,
    );
    if (cluster && mapZoom < m.getMaxZoom() - 0.05) {
      const expansionZoom =
        Number(cluster.properties.expansionZoom) || Math.floor(mapZoom) + 2;
      m.easeTo({
        center: (cluster.geometry as GeoJSON.Point).coordinates as [
          number,
          number,
        ],
        zoom: Math.min(m.getMaxZoom(), Math.max(mapZoom + 1, expansionZoom)),
      });
      return;
    }
    clearInspection();
    setPropertyFeature(null);
    setSearchActive(false);
    if (clicked.points.length) setPlace(null);
    // Any click on a place opens its analysis, whichever layers are switched on.
    else if (mapZoom >= PLACE_ZOOM) {
      setPlace({ lng: event.lngLat.lng, lat: event.lngLat.lat });
      selection.select(null);
      setLayersOpen(false);
      setSourcesOpen(false);
    }
    if (!rasterKinds.length && !clicked.points.length) return;
    setLayersOpen(false);
    setSourcesOpen(false);
    selection.select(null);
    void inspect(event, rasterKinds, clicked);
  }

  function handleMoveEnd() {
    saveView();
    setViewRevision((previous) => previous + 1);
  }

  // MapLibre listeners are bound once; they call this render's handlers.
  const mapHandlers = useRef({ click: handleMapClick, moveEnd: handleMoveEnd });
  mapHandlers.current = { click: handleMapClick, moveEnd: handleMoveEnd };

  useEffect(() => {
    const container = canvas.current;
    const page = root.current;
    if (!container || !page) return;
    setReady(false);
    let m: maplibregl.Map;
    try {
      m = createExplorerMap(container, restored.camera);
    } catch {
      setMapError(
        "Šajā pārlūkā karti neizdevās atvērt. Adrešu un uzņēmumu meklēšana joprojām ir pieejama.",
      );
      return;
    }
    mapRef.current = m;
    if (process.env.NODE_ENV === "development")
      (window as unknown as { __salikumsMap?: unknown }).__salikumsMap = m;
    readiness.current = measureMapReadiness(m);
    const removeControls = installMapControls(m, page, (height) =>
      page.style.setProperty(
        "--map-header",
        `${height ?? DEFAULT_HEADER_HEIGHT}px`,
      ),
    );
    // Install overlays as soon as the style is parsed, alongside base-map tiles.
    m.once("style.load", () => {
      installBaseLayers(m, restored.buildings3d);
      setReady(true);
      setMapError("");
    });
    const tileRetry = createTileRetry((id) => {
      try {
        recreateSource(m as never, id);
      } catch {
        // The source was removed while the retry waited.
      }
    });
    m.on("idle", () => {
      for (const id of Object.keys(m.getStyle().sources))
        if (m.isSourceLoaded(id)) tileRetry.succeeded(id);
    });
    m.on("remove", () => tileRetry.dispose());
    m.on("error", (event) => {
      const sourceId = (event as { sourceId?: string }).sourceId;
      if (sourceId && (event as { tile?: unknown }).tile)
        tileRetry.report(sourceId);
      if (sourceId === "photo-map")
        setLayerError(
          "Foto karti neizdevās pilnībā ielādēt. Pārslēdzies uz ielu karti vai mēģini vēlreiz.",
        );
      else if (sourceId && MAP_LAYER_KINDS.includes(sourceId))
        setLayerError(
          `${MAP_LAYERS[sourceId].label}: slāni neizdevās pilnībā ielādēt.`,
        );
      else if (sourceId === "parcels" || sourceId === "buildings")
        setLayerError("VZD slāni neizdevās pilnībā ielādēt.");
      else if (!sourceId)
        setMapError(
          "Kartes fonu neizdevās pilnībā ielādēt. Pārbaudi interneta savienojumu.",
        );
    });
    m.on("moveend", () => mapHandlers.current.moveEnd());
    m.on("click", (event) => mapHandlers.current.click(event));
    const resize = new ResizeObserver(() => m.resize());
    resize.observe(container);
    return () => {
      mapRef.current = null;
      inspectRequest.current?.abort();
      removeControls();
      resize.disconnect();
      m.remove();
    };
  }, [restored]);

  // The page fills the viewport below the site header (all of it in fullscreen).
  useEffect(() => {
    const page = root.current;
    const header = document.querySelector<HTMLElement>(".site-header");
    const update = () =>
      page?.style.setProperty(
        "--map-header",
        `${
          page.matches(":fullscreen, .maplibregl-pseudo-fullscreen")
            ? 0
            : (header?.getBoundingClientRect().height ?? DEFAULT_HEADER_HEIGHT)
        }px`,
      );
    update();
    if (!header) return;
    const observer = new ResizeObserver(update);
    observer.observe(header);
    return () => observer.disconnect();
  }, []);

  // Keep the URL in step with every state it records (the camera on moveend).
  useEffect(() => {
    if (ready) saveView();
  }, [
    ready,
    chosen,
    photo,
    parcels,
    buildings,
    buildings3d,
    buildingModel,
    overlays,
  ]);

  useEffect(() => {
    if (cadastre.checked && vector.checked) readiness.current?.sourcesReady();
  }, [cadastre.checked, vector.checked]);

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

  useEffect(() => {
    if (!map || !place) return;
    const marker = new maplibregl.Marker({ color: "#0071e3" })
      .setLngLat([place.lng, place.lat])
      .addTo(map);
    return () => {
      marker.remove();
    };
  }, [map, place]);

  // The sidebar marks a hovered row's place (a nearby sale) with a light ring.
  useEffect(() => {
    if (!map) return;
    const element = document.createElement("div");
    element.className = "map-hover-point";
    const marker = new maplibregl.Marker({ element });
    const stop = onHoverPoint((point) => {
      if (!point) return void marker.remove();
      marker.setLngLat([point.lng, point.lat]).addTo(map);
      // Off-screen rows bring the map to them; on-screen ones never move it.
      if (!map.getBounds().contains([point.lng, point.lat]))
        map.easeTo({ center: [point.lng, point.lat], duration: 450 });
    });
    return () => {
      stop();
      marker.remove();
    };
  }, [map]);

  useEffect(() => {
    if (!map) return;
    const clear = () =>
      map
        .getSource<GeoJSONSource>("hover-object")
        ?.setData({ type: "FeatureCollection", features: [] });
    const stop = onHoverShape((shape) =>
      map.getSource<GeoJSONSource>("hover-object")?.setData({
        type: "FeatureCollection",
        features: shape ? [shape] : [],
      }),
    );
    return () => {
      stop();
      clear();
    };
  }, [map]);

  useEffect(() => {
    map?.getSource<GeoJSONSource>("selected-object")?.setData({
      type: "FeatureCollection",
      features: propertyFeature ? [propertyFeature] : [],
    });
  }, [map, propertyFeature]);

  useEffect(() => {
    if (!map) return;
    map.setLayoutProperty(
      "photo-map",
      "visibility",
      photo ? "visible" : "none",
    );
    map.setPaintProperty("parcels", "raster-brightness-min", photo ? 0.8 : 0);
    map.setPaintProperty("parcels", "raster-brightness-max", photo ? 1 : 0.3);
    map.setPaintProperty("buildings", "raster-opacity", photo ? 0.15 : 0.38);
  }, [map, photo]);

  useEffect(() => {
    if (!map) return;
    // Keep the flat footprints at all detailed zooms when 3D is off.
    if (map.getLayer("building"))
      map.setLayerZoomRange("building", 12, buildings3d ? 14 : 24);
    map.setLayoutProperty(
      "building-3d",
      "visibility",
      buildings3d ? "visible" : "none",
    );
  }, [map, buildings3d]);

  // The plain extruded buildings stay everywhere the textured photo model or a
  // GEO RĪGA building model is absent (outside its coverage, still loading,
  // or not prepared on this server).
  useEffect(() => {
    if (!map) return;
    const covered = !buildings3d
      ? null
      : buildingModel !== "auto"
        ? georiga.coverage
        : photo
          ? reality.covered
          : null;
    const timer = setTimeout(() => {
      map.setFilter(
        "building-3d",
        (covered ? coverageFilter(covered) : null) as never,
      );
    }, 120);
    return () => clearTimeout(timer);
  }, [
    map,
    reality.covered,
    georiga.coverage,
    photo,
    buildings3d,
    buildingModel,
  ]);

  // DTM contours follow the relief overlay (its hillshade is a catalogue raster).
  const relief = !!overlays[RELIEF_KIND];
  useEffect(() => {
    if (!map) return;
    for (const id of RELIEF_CONTOUR_LAYERS)
      if (map.getLayer(id))
        map.setLayoutProperty(id, "visibility", relief ? "visible" : "none");
  }, [map, relief]);
  useEffect(() => {
    if (!relief) return;
    let current = true;
    loadGeoriga3d()
      .then((manifest) => {
        if (current) setReliefMissing(!manifest.dtm.available);
      })
      .catch(() => {});
    return () => {
      current = false;
    };
  }, [relief]);

  // Each sidebar view remembers its own scroll position.
  const sidebar = useRef<HTMLDivElement>(null);
  const sidebarScroll = useRef<Record<string, number>>({});
  const sidebarView = walk.open
    ? "walk"
    : layersOpen
      ? "layers"
      : sourcesOpen
        ? "sources"
        : measure.mode
          ? "measure"
          : chosen
            ? `${chosen.kind}:${chosen.id}`
            : place
              ? `place:${place.lng}:${place.lat}`
              : "empty";
  useLayoutEffect(() => {
    if (sidebar.current && !searchOpen)
      sidebar.current.scrollTop = sidebarScroll.current[sidebarView] ?? 0;
  }, [sidebarView, searchOpen]);

  const detail = selection.detail;
  const selectionNoun = chosen?.kind === "company" ? "uzņēmuma" : "adreses";
  const selectionTitle =
    chosen?.kind === "company"
      ? detail?.company?.name || chosen.id
      : detail?.address?.label || chosen?.id;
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
          <MapHoverSurface
            selectionKey={`${!!history.camera}:${layersOpen}:${measure.mode}:${sourcesOpen}:${walk.open}`}
            hover={false}
            className="map-tools map-tools--history"
          >
            <button
              aria-expanded={!history.camera && layersOpen}
              onClick={() => {
                history.dismiss();
                closePanels();
                setLayersOpen(!!history.camera || searchOpen || !layersOpen);
              }}
            >
              <Layers size={17} />
              <span>Slāņi</span>
            </button>
            <button
              aria-pressed={!history.camera && !!measure.mode}
              onClick={() => {
                history.dismiss();
                closePanels();
                measure.setMode(
                  history.camera || searchOpen
                    ? (measure.mode ?? "distance")
                    : measure.mode
                      ? null
                      : "distance",
                );
              }}
            >
              <Ruler size={17} />
              <span>Mērīt</span>
            </button>
            <button
              aria-pressed={!history.camera && walk.open}
              onClick={() => {
                const reopen = !walk.open || !!history.camera;
                history.dismiss();
                closePanels();
                if (reopen) walk.activate(walkOrigin);
              }}
            >
              <Footprints size={17} />
              <span>15 min</span>
            </button>
            <button
              onClick={() => (history.camera ? history.close() : openHistory())}
              aria-label="Laika mašīna"
              aria-pressed={!!history.camera}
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
              onClick={toggleSources}
            >
              <Info size={17} />
              <span>Avoti</span>
            </button>
          </MapHoverSurface>
          {!history.camera && chosen && panelsOpen && !searchOpen && (
            <button
              className="map-selection-context"
              aria-label={`Atgriezties pie ${selectionNoun}: ${selectionTitle}`}
              aria-controls="map-selection-details"
              onClick={closePanels}
            >
              <ArrowLeft size={17} aria-hidden="true" />
              <span>
                <small>Atpakaļ pie {selectionNoun}</small>
                <strong>{selectionTitle}</strong>
              </span>
            </button>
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
              ref={sidebar}
              inert={searchOpen}
              onScroll={(event) => {
                if (!searchOpen)
                  sidebarScroll.current[sidebarView] =
                    event.currentTarget.scrollTop;
              }}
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
                  query={layerQuery}
                  error={layerError}
                  realityStatus={reality.status}
                  buildingModel={buildingModel}
                  buildingsStatus={georiga.status}
                  onBuildingModelChange={setBuildingModel}
                  priceControl={prices.control}
                  data={layerData}
                  canClear={hasActiveLayers}
                  onPhotoChange={(value) => {
                    setPhoto(value);
                    setLayerError("");
                  }}
                  onBuildings3dChange={setBuildings3d}
                  onParcelsChange={(value) => {
                    setLayerError("");
                    setParcels(value);
                  }}
                  onBuildingsChange={(value) => {
                    setLayerError("");
                    setBuildings(value);
                  }}
                  onOverlaysChange={(next, clearError = true) => {
                    if (clearError) setLayerError("");
                    setOverlays(next);
                  }}
                  onQueryChange={setLayerQuery}
                  onClear={clearLayers}
                  onShowSources={() => {
                    setLayersOpen(false);
                    setSourcesOpen(true);
                  }}
                />
              )}
              {walk.panel}
              {measure.panel}
              {place && !chosen && !inspectionShown && (
                <MapPlacePanel
                  place={place}
                  hidden={panelsOpen}
                  onClose={() => setPlace(null)}
                  onOpenHistory={openHistory}
                  onPropertyChange={setPropertyFeature}
                />
              )}
              {inspectionShown && !chosen && (
                <MapObjectPanel
                  place={place}
                  inspected={inspected}
                  details={details}
                  busy={inspecting}
                  error={inspectError}
                  data={layerData}
                  hidden={panelsOpen}
                  onClose={() => {
                    clearInspection();
                    setPropertyFeature(null);
                    setPlace(null);
                  }}
                  onOpenHistory={openHistory}
                  onPropertyChange={setPropertyFeature}
                />
              )}
              {chosen && (
                <MapSelectionPanel
                  selection={chosen}
                  detail={detail}
                  loading={selection.loading}
                  error={selection.error}
                  hidden={panelsOpen}
                  propertySelected={!!propertyFeature}
                  onClose={() => selection.select(null)}
                  onRetry={selection.retry}
                  onLoadMore={selection.loadMore}
                  onOpenHistory={openHistory}
                  onPropertyChange={setPropertyFeature}
                />
              )}
              {sourcesOpen && (
                <MapSourcesPanel vectorCadastre={cadastre.vector} />
              )}
            </div>
          </div>
        </MapHoverSurface>
        {!history.camera &&
          (sourcesOpen ||
            (!layersOpen && !chosen && !place && !inspectionShown)) && (
            <button
              className="map-about"
              aria-expanded={sourcesOpen}
              onClick={toggleSources}
            >
              Dati un avoti
            </button>
          )}
      </main>
    </MapInfoProvider>
  );
}
