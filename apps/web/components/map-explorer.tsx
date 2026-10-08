"use client";
import {
  createMapSnapshotCache,
  createSnapshotPublisher,
} from "@/lib/map-snapshots";
import { MapInfoProvider, MapInfoFooter, MapInfoItem } from "./map-info";

import {
  Fragment,
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import type { HistoryCamera } from "./map-time-machine";
const MapTimeMachine = dynamic(() => import("./map-time-machine"), {
  ssr: false,
});
import * as maplibregl from "maplibre-gl";
import type { GeoJSONSource } from "maplibre-gl";
import {
  Search,
  X,
  Layers,
  Ruler,
  Footprints,
  History,
  ArrowUpRight,
  ArrowLeft,
  Undo2,
  Info,
} from "lucide-react";
import ScrollResults from "./scroll-results";
import MapHoverSurface from "./map-hover-surface";
import MapLayerIcon from "./map-layer-icon";
import { useMapWalk } from "./use-map-walk";
import { useMapPrices } from "./use-map-prices";
import { useMapReality } from "./use-map-reality";
import MapBuildingEnergy from "./map-building-energy";
import MapPropertyContext from "./map-property-context";
import MapInternetControl from "./map-internet-control";
import { INTERNET_KINDS } from "@/lib/map-internet";
import MapNoiseControl from "./map-noise-control";
import {
  RIGA_NOISE_KINDS,
  RIGA_NOISE_SOURCES,
  rigaNoiseSelection,
  selectRigaNoise,
} from "@/lib/map-noise";
import type { PropertyFeature } from "@/lib/map-property-context";
import PlaceUtilities from "./place-utilities";
import { pathDistance, polygonArea } from "@/lib/map-measure";
import { cadastralTile } from "@/lib/map-layers";
import type { OverlayInspection } from "@/lib/map-overlays";
import { MAP_LAYERS, inspectMapLayer } from "@/lib/map-catalog";
import { propertyFeatureInspection } from "@/lib/map-property-layers";
import {
  pointLayerPaint,
  pointLayerSummary,
  closestPointFeatures,
  groupedPointInspection,
} from "@/lib/map-point-presentation";
import {
  installTransitLayers,
  isMobilityLayer,
  mobilityInspection,
  mobilitySummary,
  TRANSIT_MODES,
  type MobilityMetadata,
} from "@/lib/map-mobility";
import MapMobilityInfo from "./map-mobility-info";
import {
  isCommunityLayer,
  installCommunityLayers,
  communityLayerIds,
  communityInspection,
  type CommunityMetadata,
} from "@/lib/map-community";
import MapCommunityLegend, { MapCommunitySource } from "./map-community-legend";
import {
  registerMapMarkerIcons,
  installMapMarkerLayer,
} from "@/lib/map-marker-icons";
import MapTransitResults from "./map-transit-results";
import { tariffAreaPaint, tariffAreaInspection } from "@/lib/map-tariff-areas";
import { absolutizeStyle, BASE_STYLE_URL } from "@/lib/map-basemap";
import { createTileRetry, recreateSource } from "@/lib/map-tile-retry";
import {
  PHOTO_MAP,
  PHOTO_TILE_URL,
  photoLevel,
  photoMapSource,
  photoTileSize,
} from "@/lib/map-imagery";
import { loadMapViewports, settleMapSources } from "@/lib/map-loading";
import {
  nextDetailTiles,
  preloadDetailTiles,
  viewportTiles,
  visibleVectorSources,
} from "@/lib/map-preload";
import {
  coverageFilter,
  paddedViewBounds,
  prefetchReality,
} from "@/lib/map-reality";
import { measureMapReadiness } from "@/lib/map-performance";
import { createMapRetry } from "@/lib/map-retry";
import {
  summaryLayers,
  installVectorSummaries,
  type VectorSummaryLayer,
} from "@/lib/map-vector-summaries";
import {
  VECTOR_MANIFESTS,
  vectorLayers,
  installVectorLayers,
  vectorLayerIds,
  type VectorLayer,
} from "@/lib/map-vector-overlays";
import {
  planPropertyViewport,
  findMapViewport,
  rememberMapViewport,
  type MapViewportCache,
} from "@/lib/map-viewport";
import { buildingFacts } from "@/lib/map-property";

type OverlayKind = string;
type OverlayResult = OverlayInspection;
const overlayKinds = Object.keys(MAP_LAYERS);
const nationalSnapshots = createMapSnapshotCache<GeoJSON.FeatureCollection>(
  async (url) => {
    const response = await fetch(url, { signal: AbortSignal.timeout(30000) });
    if (!response.ok) throw new Error("Layer snapshot unavailable");
    const data = await response.json();
    if (data.type !== "FeatureCollection" || !Array.isArray(data.features))
      throw new Error("Invalid layer snapshot");
    return data;
  },
);
const publishLayerSnapshot =
  createSnapshotPublisher<GeoJSON.FeatureCollection>();
const layerGroups = [
  ...new Set(overlayKinds.map((kind) => MAP_LAYERS[kind].group)),
];
const pointLayerKinds = overlayKinds.filter(
  (kind) => MAP_LAYERS[kind].type === "geojson",
);

type Point = { longitude: number; latitude: number; precision?: string };
type Company = { registration_number: string; name: string; status: string };
type Address = { code: string; label: string; updated_at?: string };
type Detail = {
  status: string;
  address: Address | null;
  map_point: Point | null;
  company?: { name?: string; address: string; address_code: string };
  registered_companies: {
    items: Company[];
    total: number;
    has_more?: boolean;
    next_offset?: number | null;
    limited?: boolean;
  };
  source?: { url: string; publisher: string; licence: string };
  notes?: string[];
};
type SearchItem = {
  id?: string;
  code?: string;
  title?: string;
  label?: string;
  description?: string;
  href?: string;
  map_point?: Point | null;
};
type Selection = { kind: "company" | "address"; id: string };
const format = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 });
const empty = { type: "FeatureCollection" as const, features: [] };

export default function MapExplorer({
  previewVariant,
}: { previewVariant?: string } = {}) {
  const framed =
    !previewVariant ||
    previewVariant === "focus" ||
    previewVariant.startsWith("focus-");
  const canvas = useRef<HTMLDivElement>(null);
  const root = useRef<HTMLElement>(null);
  const map = useRef<maplibregl.Map | null>(null);
  const [historyCamera, setHistoryCamera] = useState<HistoryCamera | null>(
    null,
  );
  const [historySidebar, setHistorySidebar] = useState<HTMLDivElement | null>(
    null,
  );
  const historyTrigger = useRef<HTMLElement | null>(null);
  const closeHistory = useCallback(() => {
    setHistoryCamera(null);
    requestAnimationFrame(() => historyTrigger.current?.focus());
  }, []);
  async function openHistory() {
    const current = map.current;
    if (!current) return;
    if (document.fullscreenElement === root.current)
      await document.exitFullscreen().catch(() => {});
    if (root.current?.classList.contains("maplibregl-pseudo-fullscreen"))
      current
        .getContainer()
        .querySelector<HTMLButtonElement>(".maplibregl-ctrl-shrink")
        ?.click();
    current.stop();
    historyTrigger.current = document.activeElement as HTMLElement | null;
    setSearchActive(false);
    setHistoryCamera({
      center: current.getCenter().toArray(),
      zoom: current.getZoom(),
    });
  }
  useEffect(() => {
    if (!historyCamera || !map.current) return;
    const current = map.current;
    const followSearch = () =>
      setHistoryCamera({
        center: current.getCenter().toArray(),
        zoom: current.getZoom(),
      });
    current.on("moveend", followSearch);
    return () => {
      current.off("moveend", followSearch);
    };
  }, [!!historyCamera]);
  useLayoutEffect(() => {
    if (!historyCamera || !root.current) return;
    const page = root.current;
    const panel = page.querySelector<HTMLElement>(".map-command-panel");
    if (!panel) return;
    const size = () =>
      page.style.setProperty(
        "--history-panel-bottom",
        `${panel.offsetTop + panel.offsetHeight + 12}px`,
      );
    const observer = new ResizeObserver(size);
    observer.observe(panel);
    size();
    return () => observer.disconnect();
  }, [!!historyCamera]);
  const canSaveView = useRef(false);
  const mapPerformance = useRef<ReturnType<typeof measureMapReadiness> | null>(
    null,
  );
  const preloadedDetails = useRef(new Map<string, number>());
  const preloadedPhoto = useRef(new Map<string, number>());
  const preloadedVectors = useRef(new Map<string, number>());
  const preserveView = useRef(false);
  const marker = useRef<maplibregl.Marker | null>(null);
  const [ready, setReady] = useState(false);
  const [vectorCadastre, setVectorCadastre] = useState(false);
  const [cadastreChecked, setCadastreChecked] = useState(false);
  const vectorCadastreRef = useRef(false);
  const [vectorOverlays, setVectorOverlays] = useState<Set<string>>(new Set());
  const [vectorMetadata, setVectorMetadata] = useState<
    Record<string, VectorLayer>
  >({});
  const [vectorRevision, setVectorRevision] = useState(0);
  const [summaryMetadata, setSummaryMetadata] = useState<VectorSummaryLayer[]>(
    [],
  );
  const [summaryKinds, setSummaryKinds] = useState<Set<string>>(new Set());
  const [summaryChecked, setSummaryChecked] = useState(false);
  const summaryRetryRevision = useRef(0);
  const retryVectors = useRef<(() => void) | null>(null);
  const vectorOverlaysRef = useRef(vectorOverlays);
  vectorOverlaysRef.current = vectorOverlays;
  const [checkedVectorOverlays, setCheckedVectorOverlays] = useState<
    Set<string>
  >(new Set());
  const vectorOverlayKinds = useRef(
    new Set(VECTOR_MANIFESTS.flatMap((entry) => entry.kinds)),
  );
  const [cadastreRevision, setCadastreRevision] = useState(0);
  const retryCadastre = useRef<(() => void) | null>(null);
  const [zoom, setZoom] = useState(6.5);
  const [mapError, setMapError] = useState("");
  const [kind, setKind] = useState<"address" | "company">("address");
  const [query, setQuery] = useState("");
  const [searchActive, setSearchActive] = useState(false);
  const [items, setItems] = useState<SearchItem[]>([]);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState("");
  const [selection, setSelection] = useState<Selection | null>(null);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [detailError, setDetailError] = useState("");
  const [loading, setLoading] = useState(false);
  const [offset, setOffset] = useState(0);
  const [attempt, setAttempt] = useState(0);
  const [layers, setLayers] = useState(
    () =>
      framed &&
      typeof window !== "undefined" &&
      window.innerWidth > 800 &&
      !new URLSearchParams(window.location.search).has("walk"),
  );
  const [layerQuery, setLayerQuery] = useState("");
  const [viewRevision, setViewRevision] = useState(0);
  const [pointRevision, setPointRevision] = useState(0);
  const [communityMetadata, setCommunityMetadata] = useState<
    Record<string, CommunityMetadata>
  >({});
  const [mobilityMetadata, setMobilityMetadata] = useState<
    Record<string, MobilityMetadata>
  >({});
  const retryPoints = useRef<(() => void) | null>(null);
  const [pointLayerStatus, setPointLayerStatus] = useState<
    Record<string, string>
  >({});
  const pointCache = useRef<
    MapViewportCache<
      GeoJSON.FeatureCollection & {
        limited?: boolean;
        mode?: string;
        total?: number;
        detailComplete?: boolean;
      }
    >
  >(new Map());
  const [photo, setPhoto] = useState(false);
  const photoRef = useRef(photo);
  photoRef.current = photo;
  const [parcels, setParcels] = useState(false);
  const [buildings, setBuildings] = useState(false);
  const [overlays, setOverlays] = useState<
    Partial<Record<OverlayKind, boolean>>
  >({});
  const overlaysRef = useRef(overlays);
  overlaysRef.current = overlays;
  const [overlayDetails, setOverlayDetails] = useState<
    Partial<Record<OverlayKind, OverlayResult>>
  >({});
  const [buildings3d, setBuildings3d] = useState(false);
  useEffect(() => {
    if (photo) prefetchReality();
  }, [photo]);
  const { status: realityStatus, covered: realityCoverage } = useMapReality(
    ready ? map.current : null,
    photo && buildings3d,
  );
  const {
    control: priceMapControl,
    enabled: pricesEnabled,
    clear: clearPrices,
  } = useMapPrices(ready ? map.current : null);
  const hasActiveLayers =
    parcels ||
    buildings ||
    buildings3d ||
    pricesEnabled ||
    Object.values(overlays).some(Boolean);
  function clearLayers() {
    setParcels(false);
    setBuildings(false);
    setBuildings3d(false);
    setOverlays({});
    setOverlayDetails({});
    setLayerError("");
    clearPrices();
  }
  const buildings3dRef = useRef(buildings3d);
  buildings3dRef.current = buildings3d;
  const buildingsRef = useRef(buildings);
  buildingsRef.current = buildings;
  const [object, setObject] = useState<{
    parcel: Record<string, unknown> | null;
    building: Record<string, unknown> | null;
  } | null>(null);
  const [propertyFeature, setPropertyFeature] =
    useState<PropertyFeature | null>(null);
  const [objectBusy, setObjectBusy] = useState(false);
  const [layerError, setLayerError] = useState("");
  const [objectError, setObjectError] = useState("");
  const inspectRequest = useRef<AbortController | null>(null);
  const [place, setPlace] = useState<{ lng: number; lat: number } | null>(null);
  const walk = useMapWalk(ready ? map.current : null);
  const placeMarker = useRef<maplibregl.Marker | null>(null);
  const [sources, setSources] = useState(false);
  const [measure, setMeasure] = useState<"distance" | "area" | null>(null);
  const measureMode = useRef(measure);
  const [measurementFinished, setMeasurementFinished] = useState(false);
  const measurementFinishedRef = useRef(false);
  measurementFinishedRef.current = measurementFinished;
  function finishMeasurement() {
    measurementFinishedRef.current = true;
    setMeasurementFinished(true);
    setPreviewPoint(null);
  }
  useEffect(() => {
    setMeasurementFinished(false);
    setPreviewPoint(null);
  }, [measure]);
  const [points, setPoints] = useState<[number, number][]>([]);
  const pointsRef = useRef(points);
  pointsRef.current = points;
  const [previewPoint, setPreviewPoint] = useState<[number, number] | null>(
    null,
  );
  const selectionRef = useRef(selection);
  const parcelsRef = useRef(parcels);
  selectionRef.current = selection;
  parcelsRef.current = parcels;
  measureMode.current = measure;

  useEffect(() => {
    if (framed && selection) {
      walk.setOpen(false);
      setLayers(false);
      setSources(false);
    }
  }, [framed, selection]);

  useEffect(() => {
    if (previewVariant) return;
    const header = document.querySelector<HTMLElement>(".site-header");
    if (!header) return;
    const update = () => {
      const fullscreen = root.current?.matches(
        ":fullscreen, .maplibregl-pseudo-fullscreen",
      );
      root.current?.style.setProperty(
        "--map-header",
        `${fullscreen ? 0 : header.getBoundingClientRect().height}px`,
      );
    };
    update();
    const observer = new ResizeObserver(update);
    observer.observe(header);
    return () => observer.disconnect();
  }, [previewVariant]);

  const saveView = () => {
    const m = map.current;
    // Initial resize and teardown can emit moveend before restored state is ready.
    if (!m || !canSaveView.current) return;
    if (previewVariant) {
      const location = new URLSearchParams(window.location.search);
      if (
        location.get("variant") !== previewVariant ||
        location.get("view") !== "map"
      )
        return;
    }
    const center = m.getCenter();
    setZoom(m.getZoom());
    const params = new URLSearchParams({
      lat: center.lat.toFixed(5),
      lng: center.lng.toFixed(5),
      z: m.getZoom().toFixed(2),
      b: m.getBearing().toFixed(1),
      p: m.getPitch().toFixed(1),
    });
    if (walk.active.current && walk.originRef.current)
      params.set(
        "walk",
        walk.originRef.current.map((v) => v.toFixed(5)).join(","),
      );
    if (walk.active.current) {
      const travel = new URLSearchParams(window.location.search);
      for (const key of ["minutes", "travel"])
        if (travel.has(key)) params.set(key, travel.get(key)!);
    }
    if (
      overlaysRef.current.internetCoverage &&
      overlaysRef.current.internetSlowOnly
    )
      params.set("speedFocus", "slow");
    const priceKind = new URLSearchParams(window.location.search).get("prices");
    if (priceKind && ["land", "house", "apartment"].includes(priceKind))
      params.set("prices", priceKind);
    const chosen = selectionRef.current;
    if (chosen) params.set(chosen.kind, chosen.id);
    if (photoRef.current) params.set("base", "photo");
    if (parcelsRef.current) params.set("parcels", "1");
    if (buildingsRef.current) params.set("buildings", "1");
    params.set("3d", buildings3dRef.current ? "1" : "0");
    for (const kind of overlayKinds)
      if (overlaysRef.current[kind]) params.set(kind, "1");
    if (previewVariant) {
      params.set("variant", previewVariant);
      params.set("view", "map");
      const previous = new URLSearchParams(window.location.search);
      for (const key of ["q", "kind"]) {
        const value = previous.get(key);
        if (value) params.set(key, value);
      }
    }
    const url = `${previewVariant ? "/" : "/map"}?${params}`;
    if (window.location.pathname + window.location.search !== url)
      window.history.replaceState(null, "", url);
  };

  useEffect(() => {
    if (!canvas.current) return;
    canSaveView.current = false;
    setReady(false);
    const params = new URLSearchParams(window.location.search);
    const lat = Number(params.get("lat"));
    const lng = Number(params.get("lng"));
    const z = Number(params.get("z"));
    const valid =
      params.has("lat") &&
      params.has("lng") &&
      lat >= 55 &&
      lat <= 59 &&
      lng >= 20 &&
      lng <= 29;
    preserveView.current = valid;
    const company = params.get("company");
    const address = params.get("address");
    if (company && /^\d{5,11}$/.test(company)) {
      setKind("company");
      setSelection({ kind: "company", id: company });
    } else if (address && /^\d{9}$/.test(address)) {
      setKind("address");
      setSelection({ kind: "address", id: address });
    }
    setPhoto(params.get("base") === "photo");
    setParcels(params.get("parcels") === "1");
    setBuildings(params.get("buildings") === "1");
    setBuildings3d(params.get("3d") === "1");
    const restoredOverlays = Object.fromEntries(
      overlayKinds.map((kind) => [kind, params.get(kind) === "1"]),
    );
    restoredOverlays.internetSlowOnly =
      restoredOverlays.internetCoverage && params.get("speedFocus") === "slow";
    const restoredNoise = rigaNoiseSelection(restoredOverlays);
    setOverlays(
      selectRigaNoise(
        restoredOverlays,
        restoredNoise.source,
        restoredNoise.period,
        restoredNoise.enabled,
      ),
    );
    maplibregl.setMaxParallelImageRequests(32);
    maplibregl.setWorkerUrl("/map-worker/maplibre-gl-worker.mjs");
    // Dense independent vector sources otherwise queue behind one decoder.
    // Keep capacity for input/rendering, and cap memory use on larger machines.
    maplibregl.setWorkerCount(
      Math.max(
        1,
        Math.min(8, Math.floor((navigator.hardwareConcurrency || 2) / 2)),
      ),
    );
    let m: maplibregl.Map;
    try {
      m = new maplibregl.Map({
        container: canvas.current,
        center: valid ? [lng, lat] : [24.6, 56.9],
        zoom: valid && z >= 4 && z <= 20 ? z : 6.5,
        bearing: Number.isFinite(Number(params.get("b")))
          ? Number(params.get("b")) % 360
          : 0,
        pitch: Math.max(0, Math.min(60, Number(params.get("p")) || 0)),
        maxZoom: 20,
        minZoom: 4,
        fadeDuration: 0,
        // Keep decoded tiles of eight zoom levels: panning back or zooming out
        // reuses them instead of fetching and decoding again.
        maxTileCacheSize: 600,
        maxTileCacheZoomLevels: 8,
        collectResourceTiming: process.env.NODE_ENV === "development",
        attributionControl: { compact: true },
        locale: {
          "FullscreenControl.Enter": "Atvērt pilnekrānā",
          "FullscreenControl.Exit": "Iziet no pilnekrāna",
        },
      });
    } catch {
      setMapError(
        "Šajā pārlūkā karti neizdevās atvērt. Adrešu un uzņēmumu meklēšana joprojām ir pieejama.",
      );
      return;
    }
    m.setStyle(BASE_STYLE_URL, {
      transformStyle: (_previous, next) =>
        absolutizeStyle(next, window.location.origin),
    });
    map.current = m;
    if (process.env.NODE_ENV === "development")
      (window as unknown as { __salikumsMap?: unknown }).__salikumsMap = m;
    mapPerformance.current = measureMapReadiness(m);
    const cadastreRetry = createMapRetry(() =>
      setCadastreRevision((value) => value + 1),
    );
    const vectorRetry = createMapRetry(() =>
      setVectorRevision((value) => value + 1),
    );
    const pointRetry = createMapRetry(
      () => setPointRevision((value) => value + 1),
      5000,
    );
    retryPoints.current = pointRetry.schedule;
    const reconnect = () => {
      cadastreRetry.schedule();
      vectorRetry.schedule();
      pointRetry.schedule();
    };
    window.addEventListener("online", reconnect);
    retryCadastre.current = cadastreRetry.schedule;
    retryVectors.current = vectorRetry.schedule;
    m.addControl(
      new maplibregl.NavigationControl({ showCompass: true }),
      "bottom-right",
    );
    const exitFallbackFullscreen = (event: KeyboardEvent) => {
      if (
        event.key === "Escape" &&
        document.fullscreenElement === root.current
      ) {
        event.preventDefault();
        void document.exitFullscreen().catch(() => {});
        return;
      }
      if (
        event.key !== "Escape" ||
        !root.current?.classList.contains("maplibregl-pseudo-fullscreen")
      )
        return;
      const exitButton = m
        .getContainer()
        .querySelector<HTMLButtonElement>(".maplibregl-ctrl-shrink");
      if (!exitButton) return;
      event.preventDefault();
      // Use the control's own action so its title, events and map resize stay in sync.
      exitButton.click();
    };
    if (!previewVariant && root.current) {
      const fullscreen = new maplibregl.FullscreenControl({
        container: root.current,
      });
      fullscreen.on("fullscreenstart", () => {
        root.current?.style.setProperty("--map-header", "0px");
      });
      fullscreen.on("fullscreenend", () => {
        const height = document
          .querySelector<HTMLElement>(".site-header")
          ?.getBoundingClientRect().height;
        root.current?.style.setProperty("--map-header", `${height ?? 64}px`);
      });
      m.addControl(fullscreen, "bottom-right");
      document.addEventListener("keydown", exitFallbackFullscreen);
    }
    m.addControl(
      new maplibregl.ScaleControl({ unit: "metric" }),
      "bottom-left",
    );
    // Install overlays as soon as the style is parsed, alongside base-map tiles.
    m.once("style.load", () => {
      // A quiet base keeps addresses and cadastral boundaries readable.
      m.setPaintProperty("water", "fill-color", "#dce7e8");
      m.setPaintProperty("park", "fill-color", "#e5ebe2");
      m.setPaintProperty("building", "fill-color", "#e1e5df");
      m.setPaintProperty("building", "fill-outline-color", "#bfc8c0");
      const firstLabel = m
        .getStyle()
        .layers.find((layer) => layer.type === "symbol")?.id;
      m.addLayer(
        {
          id: "building-3d",
          type: "fill-extrusion",
          source: "openmaptiles",
          "source-layer": "building",
          minzoom: 14,
          layout: { visibility: buildings3dRef.current ? "visible" : "none" },
          paint: {
            "fill-extrusion-base": [
              "coalesce",
              ["get", "render_min_height"],
              0,
            ],
            "fill-extrusion-height": ["coalesce", ["get", "render_height"], 0],
            "fill-extrusion-color": "#dce2da",
            "fill-extrusion-opacity": 0.85,
          },
        },
        firstLabel,
      );
      m.addSource("photo-map", photoMapSource());
      m.addLayer(
        {
          id: "photo-map",
          type: "raster",
          source: "photo-map",
          layout: { visibility: "none" },
          paint: { "raster-fade-duration": 0 },
        },
        "building-3d",
      );
      for (const name of ["parcels", "buildings"] as const) {
        m.addSource(name, {
          type: "raster",
          tiles: [cadastralTile(name)],
          tileSize: 256,
          minzoom: 4,
          maxzoom: 20,
          bounds: [20.9, 55.6, 28.3, 58.15],
          attribution:
            '© <a href="https://www.vzd.gov.lv/lv/inspire">Valsts zemes dienests</a> · CC BY 4.0',
        });
        m.addLayer({
          id: name,
          type: "raster",
          source: name,
          minzoom: 4,
          layout: { visibility: "none" },
          paint:
            name === "parcels"
              ? {
                  "raster-opacity": [
                    "interpolate",
                    ["linear"],
                    ["zoom"],
                    4,
                    0.08,
                    7,
                    0.18,
                    10,
                    0.4,
                    13,
                    1,
                  ],
                  "raster-saturation": -1,
                  "raster-brightness-max": 0.3,
                }
              : { "raster-opacity": 0.38 },
        });
      }
      registerMapMarkerIcons(m);
      for (const kind of overlayKinds) {
        const layer = MAP_LAYERS[kind];
        if (layer.type === "geojson") {
          m.addSource(kind, {
            type: "geojson",
            data: empty,
            attribution: layer.attribution,
          });
          if (isCommunityLayer(kind)) {
            installCommunityLayers(m, kind);
          } else if (kind === "publicTransport") {
            installTransitLayers(m);
            installMapMarkerLayer(m, kind, {
              id: `${kind}-stop-icons`,
              minzoom: 12,
            });
          } else if (kind === "evCharging" || kind === "fuelStations") {
            installMapMarkerLayer(m, kind);
          } else if (kind === "heatTariffs") {
            const before = m
              .getStyle()
              .layers.find((l) => l.type === "symbol")?.id;
            m.addLayer(
              {
                id: kind,
                type: "fill",
                source: kind,
                minzoom: layer.minzoom,
                layout: { visibility: "none" },
                paint: tariffAreaPaint,
              },
              before,
            );
            m.addLayer({
              id: `${kind}-labels`,
              type: "symbol",
              source: kind,
              minzoom: 8,
              filter: ["==", ["get", "hasTariff"], true],
              layout: {
                visibility: "none",
                "text-field": ["get", "label"],
                "text-font": ["Noto Sans Regular"],
                "text-size": 12,
                "text-allow-overlap": false,
                "text-padding": 5,
              },
              paint: {
                "text-color": "#344137",
                "text-halo-color": "#ffffff",
                "text-halo-width": 1.5,
              },
            });
          } else
            m.addLayer({
              id: kind,
              type: "circle",
              source: kind,
              minzoom: layer.minzoom,
              layout: { visibility: "none" },
              paint: pointLayerPaint(layer.color),
            });
          continue;
        }
        m.addSource(kind, {
          type: "raster",
          tiles: [layer.tileUrl!],
          tileSize: 256,
          minzoom: layer.minzoom,
          maxzoom: layer.maxzoom ?? 20,
          bounds: layer.bounds ?? [20.9, 55.6, 28.3, 58.15],
          attribution: layer.attribution,
        });
        m.addLayer(
          {
            id: kind,
            type: "raster",
            source: kind,
            minzoom: layer.minzoom,
            layout: { visibility: "none" },
            paint: {
              "raster-opacity": INTERNET_KINDS.some((item) => item === kind)
                ? 0.85
                : [
                    "interpolate",
                    ["linear"],
                    ["zoom"],
                    4,
                    kind === "zoning" ? 0.8 : 0.13,
                    8,
                    kind === "zoning" ? 0.85 : 0.2,
                    13,
                    kind === "zoning" ? 0.85 : 0.55,
                  ],
              "raster-brightness-max": kind === "zoning" ? 0.8 : 1,
              "raster-saturation": kind === "zoning" ? 0.3 : 0,
              // Replace the enlarged parent as soon as a sharp detail tile arrives.
              "raster-fade-duration": 0,
            },
          },
          INTERNET_KINDS.some((item) => item === kind) ? firstLabel : "parcels",
        );
      }
      m.addSource("selected-object", { type: "geojson", data: empty });
      m.addLayer({
        id: "selected-fill",
        type: "fill",
        source: "selected-object",
        paint: { "fill-color": "#186952", "fill-opacity": 0.12 },
      });
      m.addLayer({
        id: "selected-outline",
        type: "line",
        source: "selected-object",
        paint: { "line-color": "#186952", "line-width": 2.5 },
      });
      m.addSource("measurement", { type: "geojson", data: empty });
      m.addLayer({
        id: "measure-fill",
        type: "fill",
        source: "measurement",
        filter: ["==", "$type", "Polygon"],
        paint: { "fill-color": "#186952", "fill-opacity": 0.15 },
      });
      m.addLayer({
        id: "measure-line",
        type: "line",
        source: "measurement",
        filter: ["all", ["==", "$type", "LineString"], ["!=", "preview", true]],
        paint: { "line-color": "#186952", "line-width": 3 },
      });
      m.addLayer({
        id: "measure-preview",
        type: "line",
        source: "measurement",
        filter: ["==", "preview", true],
        layout: { "line-cap": "round" },
        paint: {
          "line-color": "#186952",
          "line-width": 3,
          "line-dasharray": [1, 2],
        },
      });
      m.addLayer({
        id: "measure-points",
        type: "circle",
        source: "measurement",
        filter: ["==", "$type", "Point"],
        paint: {
          "circle-radius": 5,
          "circle-color": "#186952",
          "circle-stroke-color": "white",
          "circle-stroke-width": 2,
        },
      });
      canSaveView.current = true;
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
      const failed = (event as { tile?: unknown }).tile;
      if (sourceId && failed) tileRetry.report(sourceId);
      if (sourceId === "cadastre-vector") {
        cadastreRetry.schedule();
        return;
      }
      if (
        sourceId?.startsWith("overlay-vector-") ||
        sourceId?.startsWith("summary-vector-")
      ) {
        vectorRetry.schedule();
        return;
      }
      if (sourceId === "photo-map")
        setLayerError(
          "Foto karti neizdevās pilnībā ielādēt. Pārslēdzies uz ielu karti vai mēģini vēlreiz.",
        );
      else if (sourceId && overlayKinds.includes(sourceId as OverlayKind))
        setLayerError(
          `${MAP_LAYERS[sourceId as OverlayKind].label}: slāni neizdevās pilnībā ielādēt.`,
        );
      else if (sourceId === "parcels" || sourceId === "buildings")
        setLayerError("VZD slāni neizdevās pilnībā ielādēt.");
      else if (!sourceId)
        setMapError(
          "Kartes fonu neizdevās pilnībā ielādēt. Pārbaudi interneta savienojumu.",
        );
    });
    m.on("moveend", () => {
      saveView();
      setViewRevision((previous) => previous + 1);
    });
    let previewFrame = 0;
    let latestPreview: [number, number] | null = null;
    const clearPreview = () => {
      cancelAnimationFrame(previewFrame);
      previewFrame = 0;
      latestPreview = null;
      setPreviewPoint(null);
    };
    m.on("mousemove", (event) => {
      if (
        !measureMode.current ||
        measurementFinishedRef.current ||
        !pointsRef.current.length ||
        m.isMoving()
      )
        return;
      latestPreview = [event.lngLat.lng, event.lngLat.lat];
      if (!previewFrame)
        previewFrame = requestAnimationFrame(() => {
          previewFrame = 0;
          if (
            measureMode.current &&
            !measurementFinishedRef.current &&
            pointsRef.current.length &&
            !m.isMoving()
          )
            setPreviewPoint(latestPreview);
        });
    });
    m.on("mouseout", clearPreview);
    m.on("dragstart", clearPreview);
    m.on("click", async (event) => {
      if (walk.active.current) {
        (
          event.originalEvent as MouseEvent & { priceMapSkip?: boolean }
        ).priceMapSkip = true;
        return;
      }
      if (measureMode.current) {
        (
          event.originalEvent as MouseEvent & { priceMapSkip?: boolean }
        ).priceMapSkip = true;
        clearPreview();
        if (measurementFinishedRef.current) return;
        if (measureMode.current === "area" && pointsRef.current.length >= 3) {
          const start = m.project(pointsRef.current[0]);
          if (
            Math.hypot(start.x - event.point.x, start.y - event.point.y) <= 14
          ) {
            finishMeasurement();
            return;
          }
        }
        setPoints((previous) => [
          ...previous,
          [event.lngLat.lng, event.lngLat.lat],
        ]);
        return;
      }
      if (parcelsRef.current || buildingsRef.current) {
        (
          event.originalEvent as MouseEvent & { priceMapSkip?: boolean }
        ).priceMapSkip = true;
      } else if (
        m.getLayer("sale-price-cells") &&
        m.queryRenderedFeatures(event.point, { layers: ["sale-price-cells"] })
          .length
      )
        return;
      const activeOverlays = overlayKinds.filter(
        (kind) =>
          overlaysRef.current[kind] &&
          MAP_LAYERS[kind].type !== "geojson" &&
          MAP_LAYERS[kind].inspectable !== false &&
          m.getZoom() >= MAP_LAYERS[kind].minzoom,
      );
      const visiblePointLayers = pointLayerKinds
        .filter((kind) => overlaysRef.current[kind] && kind !== "heatTariffs")
        .flatMap((kind) => [
          kind,
          `${kind}-vector-point`,
          `${kind}-stops`,
          `${kind}-stop-icons`,
        ])
        .filter((id) => m.getLayer(id));
      const clickedPoints = closestPointFeatures(
        visiblePointLayers.length
          ? m.queryRenderedFeatures(
              [
                [event.point.x - 6, event.point.y - 6],
                [event.point.x + 6, event.point.y + 6],
              ],
              { layers: visiblePointLayers },
            )
          : [],
        event.point,
        (coordinates) => m.project(coordinates),
      );
      // Polygons inspect the exact cursor location. A directly clicked
      // cadastral object at detail zoom retains its existing priority.
      const cadastreHits = [
        "cadastre-building-hit",
        "cadastre-parcel-hit",
      ].filter((id) => !!m.getLayer(id));
      const propertyUnderCursor =
        m.getZoom() >= 13 &&
        cadastreHits.length > 0 &&
        m.queryRenderedFeatures(event.point, { layers: cadastreHits }).length >
          0;
      if (
        !clickedPoints.length &&
        overlaysRef.current.publicTransport &&
        m.getLayer("publicTransport")
      ) {
        clickedPoints.push(
          ...m.queryRenderedFeatures(
            [
              [event.point.x - 3, event.point.y - 3],
              [event.point.x + 3, event.point.y + 3],
            ],
            { layers: ["publicTransport"] },
          ),
        );
      }
      if (!clickedPoints.length) {
        const civicLines = ["cycling", "regionalBuses", "trains"]
          .filter((kind) => overlaysRef.current[kind])
          .flatMap(communityLayerIds)
          .filter((id) => !!m.getLayer(id));
        if (civicLines.length)
          clickedPoints.push(
            ...m.queryRenderedFeatures(
              [
                [event.point.x - 3, event.point.y - 3],
                [event.point.x + 3, event.point.y + 3],
              ],
              { layers: civicLines },
            ),
          );
        if (!clickedPoints.length) {
          const civicAreas = [
            "buildingEnergy",
            "shelters",
            ...(!propertyUnderCursor ? ["populationDensity"] : []),
          ].filter((kind) => overlaysRef.current[kind] && m.getLayer(kind));
          if (civicAreas.length)
            clickedPoints.push(
              ...m.queryRenderedFeatures(event.point, { layers: civicAreas }),
            );
        }
      }
      if (
        !clickedPoints.length &&
        !propertyUnderCursor &&
        overlaysRef.current.heatTariffs &&
        m.getLayer("heatTariffs")
      ) {
        const area = m.queryRenderedFeatures(event.point, {
          layers: ["heatTariffs"],
        })[0];
        if (area) clickedPoints.push(area);
      }
      const visibleSummaries = [
        "notableTrees",
        "pollutionHistorical",
        "natureMonuments",
        "degradedBuildings",
        "buildings",
      ]
        .filter(
          (kind) =>
            (kind === "buildings"
              ? buildingsRef.current
              : overlaysRef.current[kind]) &&
            m.getLayer(`${kind}-vector-summary`),
        )
        .map((kind) => `${kind}-vector-summary`);
      const clickedSummaries = visibleSummaries.length
        ? m.queryRenderedFeatures(
            [
              [event.point.x - 6, event.point.y - 6],
              [event.point.x + 6, event.point.y + 6],
            ],
            { layers: visibleSummaries },
          )
        : [];
      // Only expand a dot the user actually clicked, not a nearby invisible cell.
      const aggregateCandidates = [
        ...clickedPoints,
        ...clickedSummaries,
      ].filter(
        (feature) =>
          (feature.properties?.cluster || feature.properties?.aggregate) &&
          feature.geometry.type === "Point",
      );
      aggregateCandidates.sort((a, b) => {
        const distance = (feature: typeof a) => {
          const point = m.project(
            (feature.geometry as GeoJSON.Point).coordinates as [number, number],
          );
          return Math.hypot(point.x - event.point.x, point.y - event.point.y);
        };
        return distance(a) - distance(b);
      });
      const cluster = aggregateCandidates[0];
      if (
        cluster &&
        cluster.geometry.type === "Point" &&
        m.getZoom() < m.getMaxZoom() - 0.05
      ) {
        const expansionZoom =
          Number(cluster.properties.expansionZoom) ||
          Math.floor(m.getZoom()) + 2;
        m.easeTo({
          center: cluster.geometry.coordinates as [number, number],
          zoom: Math.min(
            m.getMaxZoom(),
            Math.max(m.getZoom() + 1, expansionZoom),
          ),
        });
        return;
      }
      inspectRequest.current?.abort();
      inspectRequest.current = null;
      setObject(null);
      setObjectBusy(false);
      setObjectError("");
      setOverlayDetails({});
      setPropertyFeature(null);
      setSearchActive(false);
      if (clickedPoints.length) setPlace(null);
      const pointResults: Partial<Record<OverlayKind, OverlayResult>> = {};
      for (const feature of clickedPoints) {
        const kind = String(feature.properties.kind ?? feature.layer.id);
        const result = isCommunityLayer(kind)
          ? communityInspection(feature.properties)
          : isMobilityLayer(kind)
            ? mobilityInspection(feature.properties)
            : kind === "heatTariffs"
              ? tariffAreaInspection(feature.properties)
              : (groupedPointInspection(feature.properties) ??
                propertyFeatureInspection(feature.properties));
        const previous = pointResults[kind] ?? { items: [], limited: false };
        if (!previous.items.some((item) => item.id === result.items[0].id)) {
          if (kind === "publicTransport" || previous.items.length < 6)
            previous.items.push(...result.items);
          else previous.limited = true;
        }
        pointResults[kind] = previous;
      }
      // Any click on a place opens its analysis, whichever layers are switched on.
      if (m.getZoom() >= 13 && !clickedPoints.length) {
        const { lng, lat } = event.lngLat;
        setPlace({ lng, lat });
        setSelection(null);
        selectionRef.current = null;
        setDetail(null);
        marker.current?.remove();
        placeMarker.current?.remove();
        placeMarker.current = new maplibregl.Marker({ color: "#0071e3" })
          .setLngLat([lng, lat])
          .addTo(m);
        if (framed) {
          setLayers(false);
          setSources(false);
        }
      }
      if (!activeOverlays.length && !clickedPoints.length) return;
      const abort = new AbortController();
      inspectRequest.current = abort;
      setObjectBusy(true);
      if (framed) {
        setLayers(false);
        setSources(false);
      }
      setObjectError("");
      setObject(clickedPoints.length ? { parcel: null, building: null } : null);
      setOverlayDetails(pointResults);
      setSelection(null);
      selectionRef.current = null;
      setDetail(null);
      marker.current?.remove();
      const timer = setTimeout(() => abort.abort(), 12000);
      try {
        type Inspection = Record<string, unknown> | OverlayResult | null;
        const requests: Record<string, Promise<Inspection>> = {};
        for (const kind of activeOverlays) {
          if (kind === "forestStands" && vectorOverlaysRef.current.has(kind)) {
            const features = m.queryRenderedFeatures(event.point, {
              layers: vectorLayerIds(kind).filter((id) => !!m.getLayer(id)),
            });
            const unique = [
              ...new Map(
                features.map((feature) => [
                  feature.properties.source_id,
                  feature,
                ]),
              ).values(),
            ];
            requests[kind] = Promise.resolve({
              items: unique.slice(0, 6).map((feature) => {
                const p = feature.properties;
                const overview = p.overview === true;
                const facts = overview
                  ? [
                      {
                        label: "Attēlojums",
                        value: "Apvienotas kategoriju teritorijas",
                      },
                    ]
                  : [{ label: "Nogabala ID", value: String(p.source_id) }];
                if (p.category)
                  facts.push({
                    label: "Zemes kategorija",
                    value: String(p.category),
                  });
                if (Number(p.inventory_year) >= 1900)
                  facts.push({
                    label: "Inventarizācijas gads",
                    value: String(p.inventory_year),
                  });
                if (Number(p.age_at_inventory) > 0)
                  facts.push({
                    label: "Vecums inventarizācijā",
                    value: `${p.age_at_inventory} gadi`,
                  });
                return {
                  id: String(p.source_id),
                  title: overview
                    ? "Meža zemju pārskats"
                    : "Meža inventarizācijas nogabals",
                  facts,
                };
              }),
              limited: unique.length > 6,
            });
            continue;
          }
          // A small polygon's visible marker may be many metres from the
          // cursor at country scale. Inspect its exact interior source anchor.
          const summaryHit = clickedSummaries
            .filter((feature) => feature.properties.kind === kind)
            .toSorted((a, b) => {
              const distance = (feature: typeof a) => {
                if (feature.geometry.type !== "Point") return Infinity;
                const point = m.project(
                  feature.geometry.coordinates as [number, number],
                );
                return Math.hypot(
                  point.x - event.point.x,
                  point.y - event.point.y,
                );
              };
              return distance(a) - distance(b);
            })[0];
          const sourceLng = Number(summaryHit?.properties.source_lng);
          const sourceLat = Number(summaryHit?.properties.source_lat);
          const hasAnchor =
            Number.isFinite(sourceLng) && Number.isFinite(sourceLat);
          requests[kind] = inspectMapLayer(
            kind,
            hasAnchor ? sourceLng : event.lngLat.lng,
            hasAnchor ? sourceLat : event.lngLat.lat,
            abort.signal,
          );
        }
        const failed = await settleMapSources(
          requests,
          abort.signal,
          (kind, value) => {
            if (inspectRequest.current !== abort) return;
            if (kind === "parcels" || kind === "buildings")
              setObject((previous) => ({
                parcel: previous?.parcel ?? null,
                building: previous?.building ?? null,
                [kind === "parcels" ? "parcel" : "building"]: value,
              }));
            else {
              setObject(
                (previous) => previous ?? { parcel: null, building: null },
              );
              setOverlayDetails((previous) => ({
                ...previous,
                [kind]: value as OverlayResult,
              }));
            }
          },
        );
        if (inspectRequest.current !== abort) return;
        if (failed.length)
          setObjectError(
            `Neizdevās iegūt datus: ${failed
              .map((kind) =>
                kind === "parcels"
                  ? "Zemes vienības"
                  : kind === "buildings"
                    ? "Ēkas"
                    : MAP_LAYERS[kind as OverlayKind].label,
              )
              .join(", ")}.`,
          );
      } finally {
        clearTimeout(timer);
        if (inspectRequest.current === abort) setObjectBusy(false);
      }
    });
    const resize = new ResizeObserver(() => m.resize());
    resize.observe(canvas.current);
    return () => {
      canSaveView.current = false;
      map.current = null;
      inspectRequest.current?.abort();
      cadastreRetry.dispose();
      vectorRetry.dispose();
      pointRetry.dispose();
      retryPoints.current = null;
      window.removeEventListener("online", reconnect);
      document.removeEventListener("keydown", exitFallbackFullscreen);
      retryCadastre.current = null;
      retryVectors.current = null;
      cancelAnimationFrame(previewFrame);
      resize.disconnect();
      marker.current?.remove();
      m.remove();
    };
  }, []);

  useEffect(() => {
    if (!ready || !map.current) return;
    const m = map.current;
    const abort = new AbortController();
    const useRaster = () => {
      if (abort.signal.aborted) return;
      vectorCadastreRef.current = false;
      setVectorCadastre(false);
    };
    fetch("/api/v1/map/cadastre/vector/manifest", {
      signal: AbortSignal.any([abort.signal, AbortSignal.timeout(5000)]),
    })
      .then((response) => {
        if (!response.ok) throw new Error("Cadastral source unavailable");
        return response.json();
      })
      .then((manifest) => {
        if (abort.signal.aborted) return;
        if (!manifest?.complete || !manifest.tiles?.length) return useRaster();
        const existing = m.getSource("cadastre-vector") as
          maplibregl.VectorTileSource | undefined;
        if (existing) {
          existing.setTiles(manifest.tiles);
          vectorCadastreRef.current = true;
          setVectorCadastre(true);
          return;
        }
        m.addSource("cadastre-vector", {
          type: "vector",
          // One cadastral reference spans every tile fragment of the same parcel.
          promoteId: {
            parcels: "cadastral_reference",
            buildings: "cadastral_reference",
          },
          tiles: manifest.tiles,
          minzoom: manifest.minzoom,
          maxzoom: manifest.maxzoom,
          bounds: manifest.bounds,
          attribution:
            '© <a href="https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atverti-telpiskie-dati">Valsts zemes dienests</a> · CC BY 4.0',
        });
        m.addLayer(
          {
            id: "cadastre-parcel-hit",
            type: "fill",
            source: "cadastre-vector",
            "source-layer": "parcels",
            minzoom: 13,
            layout: { visibility: "visible" },
            paint: {
              "fill-color": "#187d68",
              "fill-opacity": [
                "case",
                ["boolean", ["feature-state", "parcelHover"], false],
                0.2,
                0,
              ],
              "fill-opacity-transition": { duration: 0 },
            },
          },
          "parcels",
        );
        m.addLayer(
          {
            id: "cadastre-parcels",
            type: "line",
            source: "cadastre-vector",
            "source-layer": "parcels",
            minzoom: 4,
            layout: { visibility: parcelsRef.current ? "visible" : "none" },
            paint: {
              "line-color": "#3f7167",
              "line-width": [
                "interpolate",
                ["linear"],
                ["zoom"],
                4,
                0.35,
                12,
                0.65,
                16,
                1.3,
              ],
              "line-opacity": [
                "interpolate",
                ["linear"],
                ["zoom"],
                4,
                0.12,
                9,
                0.25,
                13,
                0.75,
                16,
                0.95,
              ],
            },
          },
          "parcels",
        );
        m.addLayer(
          {
            id: "cadastre-building-hit",
            type: "fill",
            source: "cadastre-vector",
            "source-layer": "buildings",
            minzoom: 13,
            paint: {
              "fill-color": "#187d68",
              "fill-opacity": [
                "case",
                ["boolean", ["feature-state", "parcelHover"], false],
                0.3,
                0,
              ],
              "fill-opacity-transition": { duration: 0 },
            },
          },
          "parcels",
        );
        m.addLayer(
          {
            id: "cadastre-buildings",
            type: "fill",
            source: "cadastre-vector",
            "source-layer": "buildings",
            minzoom: 12,
            layout: { visibility: buildingsRef.current ? "visible" : "none" },
            paint: {
              "fill-color": "#526e68",
              "fill-opacity": 0.24,
              "fill-outline-color": "#34564e",
            },
          },
          "parcels",
        );
        m.addLayer(
          {
            id: "cadastre-parcel-hover",
            type: "line",
            source: "cadastre-vector",
            "source-layer": "parcels",
            minzoom: 13,
            layout: { visibility: "visible" },
            paint: {
              "line-color": "#126c59",
              "line-width": 3,
              "line-opacity": [
                "case",
                ["boolean", ["feature-state", "parcelHover"], false],
                1,
                0,
              ],
              "line-opacity-transition": { duration: 0 },
            },
          },
          "parcels",
        );
        vectorCadastreRef.current = true;
        m.setLayoutProperty("parcels", "visibility", "none");
        m.setLayoutProperty("buildings", "visibility", "none");
        setVectorCadastre(true);
      })
      .catch(() => {
        useRaster();
        if (!abort.signal.aborted) retryCadastre.current?.();
      })
      .finally(() => {
        if (!abort.signal.aborted) setCadastreChecked(true);
      });
    return () => abort.abort();
  }, [ready, cadastreRevision]);

  useEffect(() => {
    if (!ready || !map.current) return;
    const m = map.current;
    const abort = new AbortController();
    // Each completed source becomes usable independently. A slow/unavailable
    // provider cannot hold the other local snapshots or their raster fallbacks.
    for (const [index, entry] of VECTOR_MANIFESTS.entries()) {
      const publish = (installed: string[], metadata: VectorLayer[] = []) => {
        if (abort.signal.aborted) return;
        setVectorOverlays(
          (previous) =>
            new Set(
              [...previous]
                .filter((kind) => !entry.kinds.includes(kind))
                .concat(installed),
            ),
        );
        setVectorMetadata((previous) => ({
          ...Object.fromEntries(
            Object.entries(previous).filter(
              ([kind]) => !entry.kinds.includes(kind),
            ),
          ),
          ...Object.fromEntries(metadata.map((layer) => [layer.id, layer])),
        }));
      };
      void fetch(entry.url, {
        signal: AbortSignal.any([abort.signal, AbortSignal.timeout(5000)]),
      })
        .then((response) => {
          if (!response.ok) throw new Error("Overlay source unavailable");
          return response.json();
        })
        .then((manifest) => {
          if (abort.signal.aborted) return;
          const available = vectorLayers(manifest, entry.kinds).map(
            (layer) => ({
              ...layer,
              attribution:
                layer.attribution ??
                (layer.id === "forestStands"
                  ? "VMD / Meža valsts reģistrs · CC0"
                  : MAP_LAYERS[layer.id].attribution),
            }),
          );
          const installed = installVectorLayers(
            m,
            available,
            overlaysRef.current,
            `overlay-vector-${index}`,
            vectorRevision > 0,
            () => retryVectors.current?.(),
          );
          publish(installed, available);
          if (
            entry.kinds.some((kind) => pointLayerKinds.includes(kind)) &&
            (installed.length < entry.kinds.length ||
              manifest.refreshing === true)
          )
            retryVectors.current?.();
        })
        .catch(() => {
          // A failed generation refresh restores the original source instead
          // of leaving the map permanently blank behind a stale vector source.
          publish([]);
          if (!abort.signal.aborted) retryVectors.current?.();
        })
        .finally(() => {
          if (!abort.signal.aborted)
            setCheckedVectorOverlays(
              (previous) => new Set([...previous, ...entry.kinds]),
            );
        });
    }
    return () => abort.abort();
  }, [ready, vectorRevision]);

  useEffect(() => {
    if (!ready || !map.current) return;
    const abort = new AbortController();
    void fetch("/api/v1/map/vector-summaries/manifest", {
      signal: AbortSignal.any([abort.signal, AbortSignal.timeout(5000)]),
    })
      .then((response) => {
        if (!response.ok) throw new Error("Overview source unavailable");
        return response.json();
      })
      .then((manifest) => {
        if (!abort.signal.aborted) setSummaryMetadata(summaryLayers(manifest));
      })
      .catch(() => {
        if (!abort.signal.aborted) retryVectors.current?.();
      })
      .finally(() => {
        if (!abort.signal.aborted) setSummaryChecked(true);
      });
    return () => abort.abort();
  }, [ready, vectorRevision]);

  useEffect(() => {
    if (!ready || !map.current) return;
    const retry = vectorRevision > summaryRetryRevision.current;
    summaryRetryRevision.current = vectorRevision;
    const installed = installVectorSummaries(
      map.current,
      summaryMetadata.filter((layer) => layer.id !== "buildings"),
      overlays,
      retry,
      () => retryVectors.current?.(),
    );
    setSummaryKinds(new Set(installed));
  }, [ready, summaryMetadata, overlays, buildings, vectorRevision]);

  useEffect(() => {
    const m = map.current;
    if (!ready || !m) return;
    for (const kind of ["notableTrees", "pollutionHistorical"]) {
      const id = `${kind}-vector-point`;
      const summary = summaryMetadata.find((layer) => layer.id === kind);
      if (m.getLayer(id))
        m.setLayerZoomRange(
          id,
          summaryKinds.has(kind) ? (summary?.replaceNativePointsBelow ?? 4) : 4,
          24,
        );
    }
  }, [ready, vectorOverlays, summaryKinds, summaryMetadata]);

  useEffect(() => {
    if (
      cadastreChecked &&
      summaryChecked &&
      checkedVectorOverlays.size === vectorOverlayKinds.current.size
    )
      mapPerformance.current?.sourcesReady();
  }, [cadastreChecked, checkedVectorOverlays, summaryChecked]);

  useEffect(() => {
    const m = map.current;
    if (!ready || !vectorCadastre || measure || !m) return;
    let hovered:
      { layer: "parcels" | "buildings"; id: string | number } | undefined;
    let frame = 0;
    let point: [number, number] | null = null;
    const removeHover = () => {
      if (hovered && m.getSource("cadastre-vector"))
        m.removeFeatureState(
          {
            source: "cadastre-vector",
            sourceLayer: hovered.layer,
            id: hovered.id,
          },
          "parcelHover",
        );
      hovered = undefined;
    };
    const clear = () => {
      cancelAnimationFrame(frame);
      frame = 0;
      point = null;
      if (map.current !== m) return;
      removeHover();
      m.getCanvas().style.cursor = measureMode.current ? "crosshair" : "";
    };
    const move = (event: maplibregl.MapMouseEvent) => {
      if (m.isMoving() || m.getZoom() < 13 || measureMode.current) {
        clear();
        return;
      }
      point = [event.point.x, event.point.y];
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        if (
          !point ||
          !m.getLayer("cadastre-parcel-hit") ||
          !m.getLayer("cadastre-building-hit")
        )
          return;
        const buildingHit = m.queryRenderedFeatures(point, {
          layers: ["cadastre-building-hit"],
        })[0];
        const parcelHit = buildingHit
          ? undefined
          : m.queryRenderedFeatures(point, {
              layers: ["cadastre-parcel-hit"],
            })[0];
        const id = (buildingHit ?? parcelHit)?.id;
        const layer = buildingHit ? "buildings" : "parcels";
        if (id === hovered?.id && layer === hovered?.layer) return;
        removeHover();
        if (id !== undefined) {
          hovered = { layer, id };
          m.setFeatureState(
            { source: "cadastre-vector", sourceLayer: layer, id },
            { parcelHover: true },
          );
        }
        m.getCanvas().style.cursor = id !== undefined ? "pointer" : "";
      });
    };
    m.on("mousemove", move);
    m.on("movestart", clear);
    m.getCanvas().addEventListener("mouseleave", clear);
    return () => {
      clear();
      m.off("mousemove", move);
      m.off("movestart", clear);
      m.getCanvas().removeEventListener("mouseleave", clear);
    };
  }, [ready, vectorCadastre, measure]);

  useEffect(() => {
    if (!ready || !map.current?.getLayer("parcels")) return;
    const m = map.current;
    for (const [kind, visible] of [
      ["parcels", parcels],
      ["buildings", buildings],
    ] as const) {
      m.setLayoutProperty(
        kind,
        "visibility",
        visible && cadastreChecked && !vectorCadastre ? "visible" : "none",
      );
      if (m.getLayer(`cadastre-${kind}`))
        m.setLayoutProperty(
          `cadastre-${kind}`,
          "visibility",
          visible && vectorCadastre ? "visible" : "none",
        );
    }
    if (m.getLayer("cadastre-parcel-hit"))
      m.setLayoutProperty(
        "cadastre-parcel-hit",
        "visibility",
        vectorCadastre ? "visible" : "none",
      );
    if (m.getLayer("cadastre-parcel-hover"))
      m.setLayoutProperty(
        "cadastre-parcel-hover",
        "visibility",
        vectorCadastre ? "visible" : "none",
      );
    saveView();
  }, [parcels, buildings, ready, vectorCadastre, cadastreChecked]);

  useEffect(() => {
    if (!ready || !map.current?.getLayer("parcels")) return;
    const m = map.current;
    // Keep the flat footprints at all detailed zooms when 3D is off.
    if (m.getLayer("building"))
      m.setLayerZoomRange("building", 12, buildings3d ? 14 : 24);
    if (m.getLayer("building-3d"))
      m.setLayoutProperty(
        "building-3d",
        "visibility",
        buildings3d ? "visible" : "none",
      );
    saveView();
  }, [buildings3d, ready]);

  // The plain extruded buildings stay everywhere the textured photo model is
  // absent (outside its coverage, or while a scene is still loading).
  useEffect(() => {
    if (!ready || !map.current?.getLayer("building-3d")) return;
    const m = map.current;
    const timer = setTimeout(() => {
      m.setFilter(
        "building-3d",
        (photo && buildings3d
          ? coverageFilter(realityCoverage)
          : null) as never,
      );
    }, 120);
    return () => clearTimeout(timer);
  }, [realityCoverage, photo, buildings3d, ready]);

  const speedFocus = useRef(false);
  useEffect(() => {
    const slow = !!overlays.internetSlowOnly;
    if (!ready || speedFocus.current === slow) return;
    const source = map.current?.getSource("internetCoverage") as
      maplibregl.RasterTileSource | undefined;
    if (!source) return;
    source.setTiles([
      `${MAP_LAYERS.internetCoverage.tileUrl}${slow ? "&slow=true" : ""}`,
    ]);
    speedFocus.current = slow;
  }, [ready, overlays.internetSlowOnly]);

  useEffect(() => {
    if (!ready || !map.current?.getLayer("parcels")) return;
    for (const kind of overlayKinds) {
      for (const id of [
        ...communityLayerIds(kind),
        `${kind}-density`,
        `${kind}-labels`,
      ]) {
        if (map.current.getLayer(id))
          map.current.setLayoutProperty(
            id,
            "visibility",
            overlays[kind] &&
              !vectorOverlays.has(kind) &&
              (!vectorOverlayKinds.current.has(kind) ||
                checkedVectorOverlays.has(kind))
              ? "visible"
              : "none",
          );
      }
      for (const id of vectorLayerIds(kind)) {
        if (map.current.getLayer(id))
          map.current.setLayoutProperty(
            id,
            "visibility",
            overlays[kind] && vectorOverlays.has(kind) ? "visible" : "none",
          );
      }
    }
    saveView();
  }, [overlays, ready, vectorOverlays, checkedVectorOverlays]);

  useEffect(() => {
    if (!ready || !map.current?.getLayer("parcels")) return;
    const m = map.current;
    const abort = new AbortController();
    const connection = (
      navigator as Navigator & { connection?: { saveData?: boolean } }
    ).connection;
    if (connection?.saveData) return;
    let started = false;
    const preload = () => {
      if (started || abort.signal.aborted || m.isMoving() || document.hidden)
        return;
      started = true;
      const center = m.getCenter();
      const urls = nextDetailTiles(
        center.lng,
        center.lat,
        m.getZoom(),
        overlayKinds
          .filter((kind) => overlays[kind] && !vectorOverlays.has(kind))
          .map((kind) => MAP_LAYERS[kind]),
      );
      void preloadDetailTiles(urls, abort.signal, preloadedDetails.current);
    };
    const cancel = () => abort.abort();
    m.on("idle", preload);
    m.on("movestart", cancel);
    if (m.loaded()) preload();
    return () => {
      cancel();
      m.off("idle", preload);
      m.off("movestart", cancel);
    };
  }, [overlays, ready, viewRevision, vectorOverlays]);

  // Vector layers: while the user looks at the map, the tiles around the view
  // (and the next zoom's center) are requested so the server has generated and
  // cached them before a pan or zoom needs them. MapLibre only asks for the
  // visible tiles, so a pan into new ground would otherwise wait on generation.
  useEffect(() => {
    if (!ready || !map.current) return;
    const m = map.current;
    const connection = (
      navigator as Navigator & { connection?: { saveData?: boolean } }
    ).connection;
    if (connection?.saveData) return;
    let abort = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const run = () => {
      if (m.isMoving() || document.hidden) return;
      const sources = visibleVectorSources(
        m.getStyle() as unknown as Parameters<typeof visibleVectorSources>[0],
      );
      if (!sources.length) return;
      const bounds = paddedViewBounds(m);
      const c = m.getCenter();
      const urls: string[] = [];
      for (const { template, minzoom, maxzoom } of sources) {
        const z = Math.min(maxzoom, Math.max(minzoom, Math.floor(m.getZoom())));
        urls.push(...viewportTiles(template, bounds, z, [c.lng, c.lat], 1, 40));
        if (z < maxzoom)
          urls.push(
            ...viewportTiles(template, bounds, z + 1, [c.lng, c.lat], 0, 4),
          );
      }
      abort.abort();
      abort = new AbortController();
      void preloadDetailTiles(
        [...new Set(urls)],
        abort.signal,
        preloadedVectors.current,
        fetch,
        4,
      );
    };
    const settle = () => {
      clearTimeout(timer);
      timer = setTimeout(run, 400);
    };
    const cancel = () => {
      clearTimeout(timer);
      abort.abort();
    };
    m.on("moveend", settle);
    m.on("movestart", cancel);
    m.on("styledata", settle);
    settle();
    return () => {
      cancel();
      m.off("moveend", settle);
      m.off("movestart", cancel);
      m.off("styledata", settle);
    };
  }, [ready, overlays, vectorOverlays, parcels, buildings]);

  // Foto karte tiles for the current view are fetched into the cache while the
  // street map is shown (and a ring around the view while photo is shown), so a
  // toggle, pan or zoom finds them already local instead of waiting on a fetch.
  useEffect(() => {
    if (!ready || !map.current?.getLayer("photo-map")) return;
    const m = map.current;
    const connection = (
      navigator as Navigator & { connection?: { saveData?: boolean } }
    ).connection;
    if (connection?.saveData) return;
    let abort = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const run = () => {
      if (m.isMoving() || document.hidden || m.getZoom() < 4) return;
      const bounds = paddedViewBounds(m);
      const c = m.getCenter();
      const size = photoTileSize();
      const level = photoLevel(m.getZoom(), size);
      const view = (z: number, ring: number, limit: number) =>
        viewportTiles(PHOTO_TILE_URL, bounds, z, [c.lng, c.lat], ring, limit);
      // While photo is shown MapLibre loads the view itself; only the ring,
      // the next zoom's center and the parent level are worth fetching ahead.
      const urls = photo
        ? [
            ...view(level, 1, 48),
            ...(level < 17 ? view(level + 1, 0, 9) : []),
            ...(level > 4 ? view(level - 1, 0, 6) : []),
          ]
        : [
            ...view(level, 1, 72),
            ...(level < 17 ? view(level + 1, 0, 12) : []),
            ...(level > 4 ? view(level - 1, 0, 9) : []),
          ];
      abort.abort();
      abort = new AbortController();
      void preloadDetailTiles(
        [...new Set(urls)],
        abort.signal,
        preloadedPhoto.current,
        fetch,
        6,
      );
    };
    const settle = () => {
      clearTimeout(timer);
      timer = setTimeout(run, 150);
    };
    const cancel = () => {
      clearTimeout(timer);
      abort.abort();
    };
    m.on("moveend", settle);
    m.on("movestart", cancel);
    settle();
    return () => {
      cancel();
      m.off("moveend", settle);
      m.off("movestart", cancel);
    };
  }, [photo, ready]);

  // National layers are independent of the camera. Turning them off only hides
  // the installed source; movement cannot cancel or restart their initial load.
  useEffect(() => {
    if (!ready || !map.current) return;
    const m = map.current;
    let disposed = false;
    for (const kind of pointLayerKinds) {
      const layer = MAP_LAYERS[kind];
      if (layer.dataScope !== "national" || !overlays[kind] || !layer.dataUrl)
        continue;
      const source = m.getSource(kind) as GeoJSONSource | undefined;
      if (!source) continue;
      if (!nationalSnapshots.peek(layer.dataUrl))
        setPointLayerStatus((previous) => ({
          ...previous,
          [kind]: "Ielādē slāņa datus…",
        }));
      void nationalSnapshots
        .load(layer.dataUrl)
        .then((data) => {
          if (disposed) return;
          publishLayerSnapshot(source, data);
          const metadata = (
            data as GeoJSON.FeatureCollection & { metadata?: MobilityMetadata }
          ).metadata;
          if (isCommunityLayer(kind) && metadata) {
            setCommunityMetadata((previous) =>
              previous[kind] === metadata
                ? previous
                : { ...previous, [kind]: metadata as CommunityMetadata },
            );
          }
          if (isMobilityLayer(kind) && metadata) {
            setMobilityMetadata((previous) =>
              previous[kind] === metadata
                ? previous
                : { ...previous, [kind]: metadata },
            );
          }
          setPointLayerStatus((previous) =>
            previous[kind] ? { ...previous, [kind]: "" } : previous,
          );
        })
        .catch(() => {
          if (disposed) return;
          setPointLayerStatus((previous) => ({
            ...previous,
            [kind]: "Slāni neizdevās ielādēt. Mēģinām vēlreiz…",
          }));
          retryPoints.current?.();
        });
    }
    return () => {
      disposed = true;
    };
  }, [overlays, ready, pointRevision]);

  useEffect(() => {
    if (!ready || !map.current?.getLayer("parcels")) return;
    const m = map.current;
    const abort = new AbortController();
    const finishTiming = mapPerformance.current?.beginData();
    const cancel = () => {
      abort.abort();
      finishTiming?.();
    };
    m.on("movestart", cancel);
    // Effects run after moveend or a toggle, so no additional debounce is needed.
    const load = () => {
      if (m.isMoving()) return finishTiming?.();
      const bounds = m.getBounds();
      const plan = planPropertyViewport(
        [
          bounds.getWest(),
          bounds.getSouth(),
          bounds.getEast(),
          bounds.getNorth(),
        ],
        m.getZoom(),
      );
      const queryZoom = plan.status === "ready" ? plan.queryZoom : m.getZoom();
      const jobs: (() => Promise<void>)[] = [];
      let needsRetry = false;
      for (const kind of pointLayerKinds) {
        const layer = MAP_LAYERS[kind];
        if (layer.dataScope === "national") continue;
        const source = m.getSource(kind) as GeoJSONSource | undefined;
        if (!source) continue;
        if (vectorOverlays.has(kind)) {
          setPointLayerStatus((previous) =>
            previous[kind] ? { ...previous, [kind]: "" } : previous,
          );
          continue;
        }
        if (
          !overlays[kind] ||
          m.getZoom() < layer.minzoom ||
          plan.status === "outside" ||
          plan.status === "invalid"
        ) {
          continue;
        }
        if (plan.status !== "ready") continue;
        const url = `${layer.dataUrl}?${new URLSearchParams({ bbox: plan.query.join(","), limit: "500", zoom: String(queryZoom), v: "3" })}`;
        const publish = (
          data: GeoJSON.FeatureCollection & {
            limited?: boolean;
            mode?: string;
            total?: number;
            detailComplete?: boolean;
          },
        ) => {
          if (abort.signal.aborted) return;
          publishLayerSnapshot(source, data);
          setPointLayerStatus((previous) => ({
            ...previous,
            [kind]: kind === "heatTariffs" ? "" : pointLayerSummary(data),
          }));
        };
        const cached = findMapViewport(
          pointCache.current,
          kind,
          plan.viewport,
          queryZoom,
        );
        if (cached) {
          publish(cached);
          continue;
        }
        setPointLayerStatus((previous) => ({
          ...previous,
          [kind]: "Ielādē objektus…",
        }));
        jobs.push(() =>
          fetch(url, {
            signal: AbortSignal.any([abort.signal, AbortSignal.timeout(8000)]),
          })
            .then(async (response) => {
              if (!response.ok)
                throw new Error("Avots pašlaik neatbild. Mēģinām vēlreiz…");
              const data = await response.json();
              if (
                data.type !== "FeatureCollection" ||
                !Array.isArray(data.features)
              )
                throw new Error("Avots atgrieza nederīgus datus.");
              if (abort.signal.aborted) return;
              rememberMapViewport(
                pointCache.current,
                kind,
                plan,
                queryZoom,
                data,
                abort.signal,
              );
              publish(data);
            })
            .catch(() => {
              if (!abort.signal.aborted) {
                setPointLayerStatus((previous) => ({
                  ...previous,
                  [kind]: "Slāni neizdevās atjaunot. Mēģinām vēlreiz…",
                }));
                needsRetry = true;
              }
            }),
        );
      }
      void loadMapViewports(jobs, abort.signal).finally(() => {
        finishTiming?.();
        // A failing sibling must not repeatedly cancel healthy in-flight loads.
        if (needsRetry && !abort.signal.aborted) retryPoints.current?.();
      });
    };
    load();
    return () => {
      cancel();
      m.off("movestart", cancel);
    };
  }, [overlays, ready, viewRevision, pointRevision, vectorOverlays]);

  useEffect(() => {
    if (!ready || !map.current?.getLayer("parcels")) return;
    const m = map.current;
    m.setLayoutProperty("photo-map", "visibility", photo ? "visible" : "none");
    m.setPaintProperty("parcels", "raster-brightness-min", photo ? 0.8 : 0);
    m.setPaintProperty("parcels", "raster-brightness-max", photo ? 1 : 0.3);
    m.setPaintProperty("buildings", "raster-opacity", photo ? 0.15 : 0.38);
    saveView();
  }, [photo, ready]);

  useEffect(() => {
    if (ready) saveView();
  }, [selection, ready]);

  useEffect(() => {
    const header = document.querySelector(".site-header");
    const update = () =>
      root.current?.style.setProperty(
        "--map-header",
        `${header?.getBoundingClientRect().height ?? 64}px`,
      );
    update();
    const observer = new ResizeObserver(update);
    if (header) observer.observe(header);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const q = query.trim();
    setItems([]);
    setSearchError("");
    if (q.length < 3) {
      setSearching(false);
      return;
    }
    const abort = new AbortController();
    setSearching(true);
    const timer = setTimeout(async () => {
      try {
        const url =
          kind === "address"
            ? `/api/v1/map/search?q=${encodeURIComponent(q)}`
            : `/api/v1/search?q=${encodeURIComponent(q)}&kind=companies`;
        const response = await fetch(url, { signal: abort.signal });
        if (!response.ok) throw new Error();
        const data = await response.json();
        if (data.status === "unavailable" || data.unavailable?.length)
          throw new Error();
        if (!abort.signal.aborted) setItems(data.items);
      } catch {
        if (!abort.signal.aborted)
          setSearchError("Meklēšana pašlaik nav pieejama. Mēģini vēlreiz.");
      } finally {
        if (!abort.signal.aborted) setSearching(false);
      }
    }, 350);
    return () => {
      clearTimeout(timer);
      abort.abort();
    };
  }, [query, kind]);

  useEffect(() => {
    if (!selection) return;
    const abort = new AbortController();
    setLoading(true);
    setDetailError("");
    const url =
      selection.kind === "company"
        ? `/api/v1/companies/${selection.id}/address?offset=${offset}`
        : `/api/v1/map/address/${selection.id}?offset=${offset}`;
    fetch(url, { signal: abort.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error();
        return response.json() as Promise<Detail>;
      })
      .then((data) => {
        if (abort.signal.aborted) return;
        if (
          offset &&
          !data.registered_companies.items.length &&
          offset < data.registered_companies.total
        )
          throw new Error("Empty page");
        setDetail((old) =>
          offset && old
            ? {
                ...data,
                registered_companies: {
                  ...data.registered_companies,
                  items: [
                    ...old.registered_companies.items,
                    ...data.registered_companies.items,
                  ],
                },
              }
            : data,
        );
      })
      .catch(() => {
        if (!abort.signal.aborted)
          setDetailError("Adreses datus neizdevās ielādēt.");
      })
      .finally(() => {
        if (!abort.signal.aborted) setLoading(false);
      });
    return () => abort.abort();
  }, [selection, offset, attempt]);

  useEffect(() => {
    if (!ready || !map.current?.getLayer("parcels")) return;
    marker.current?.remove();
    marker.current = null;
    if (detail?.map_point) {
      const { longitude, latitude } = detail.map_point;
      marker.current = new maplibregl.Marker({ color: "#186952" })
        .setLngLat([longitude, latitude])
        .addTo(map.current);
      if (!offset && !preserveView.current) {
        const canvasBounds = map.current.getContainer().getBoundingClientRect();
        const command =
          root.current?.querySelector<HTMLElement>(".map-command-panel");
        const panelOverMap =
          command &&
          command.getBoundingClientRect().right > canvasBounds.left + 8;
        // CSS min()/percentage max-height stays unresolved in getComputedStyle.
        // Match the compact sidebar cap so selected pins remain below its surface.
        const compactPanelHeight = Math.min(
          window.innerHeight * 0.7,
          (root.current?.clientHeight ?? canvasBounds.height) - 60,
        );
        const focusOffset: [number, number] = framed
          ? panelOverMap
            ? [
                0,
                Math.max(
                  0,
                  Math.min(
                    compactPanelHeight / 2,
                    canvasBounds.height / 2 - 70,
                  ),
                ),
              ]
            : [0, 0]
          : window.innerWidth > 700
            ? [180, 0]
            : [0, -90];
        map.current.easeTo({
          center: [longitude, latitude],
          zoom: 17,
          duration: window.matchMedia("(prefers-reduced-motion: reduce)")
            .matches
            ? 0
            : 700,
          offset: focusOffset,
        });
      }
    }
  }, [detail?.map_point?.latitude, detail?.map_point?.longitude, ready]);

  useEffect(() => {
    if (!ready || !map.current?.getLayer("parcels")) return;
    const m = map.current;
    m.getCanvas().style.cursor =
      measure && !measurementFinished ? "crosshair" : "";
    if (measure) m.doubleClickZoom.disable();
    else m.doubleClickZoom.enable();
  }, [measure, measurementFinished, ready]);

  useEffect(() => {
    if (!ready || !map.current?.getLayer("parcels")) return;
    const m = map.current;
    const features: GeoJSON.Feature[] = points.map((point) => ({
      type: "Feature",
      properties: {},
      geometry: { type: "Point", coordinates: point },
    }));
    const livePoints =
      points.length && previewPoint ? [...points, previewPoint] : points;
    if (measure === "area" && livePoints.length > 2)
      features.push({
        type: "Feature",
        properties: {},
        geometry: {
          type: "Polygon",
          coordinates: [[...livePoints, livePoints[0]]],
        },
      });
    if (points.length > 1)
      features.push({
        type: "Feature",
        properties: {},
        geometry: { type: "LineString", coordinates: points },
      });
    if (points.length && previewPoint)
      features.push({
        type: "Feature",
        properties: { preview: true },
        geometry: {
          type: "LineString",
          coordinates:
            measure === "area" && points.length > 1
              ? [points[points.length - 1], previewPoint, points[0]]
              : [points[points.length - 1], previewPoint],
        },
      });
    else if (measure === "area" && points.length > 2)
      features.push({
        type: "Feature",
        properties: { preview: !measurementFinished },
        geometry: {
          type: "LineString",
          coordinates: [points[points.length - 1], points[0]],
        },
      });
    (m.getSource("measurement") as GeoJSONSource).setData({
      type: "FeatureCollection",
      features,
    });
  }, [points, previewPoint, measure, measurementFinished, ready]);

  useEffect(() => {
    if (!ready || !map.current?.getLayer("parcels")) return;
    const features: GeoJSON.Feature[] = propertyFeature
      ? [propertyFeature]
      : [object?.parcel, object?.building].flatMap((item) =>
          item?._geometry
            ? [
                {
                  type: "Feature" as const,
                  properties: {},
                  geometry: item._geometry as GeoJSON.Geometry,
                },
              ]
            : [],
        );
    (map.current.getSource("selected-object") as GeoJSONSource).setData({
      type: "FeatureCollection",
      features,
    });
  }, [object, propertyFeature, ready]);

  const choose = (item: SearchItem) => {
    const id =
      kind === "address"
        ? item.code
        : item.href?.match(/company\/(\d{5,11})/)?.[1] || item.id;
    if (!id) return;
    inspectRequest.current?.abort();
    inspectRequest.current = null;
    setObject(null);
    setPropertyFeature(null);
    setObjectError("");
    setObjectBusy(false);
    preserveView.current = false;
    setSelection({ kind, id });
    setDetail(null);
    setOffset(0);
    setQuery("");
    setSearchActive(false);
    setMeasure(null);
    setPoints([]);
    setMeasurementFinished(false);
  };
  useEffect(() => {
    if (selection) setPlace(null);
  }, [selection]);
  useEffect(() => {
    if (!place) {
      placeMarker.current?.remove();
      placeMarker.current = null;
    }
  }, [place]);
  const closeDetail = () => {
    setSelection(null);
    selectionRef.current = null;
    setDetail(null);
    marker.current?.remove();
    saveView();
  };
  const livePoints =
    points.length && previewPoint ? [...points, previewPoint] : points;
  const distance = pathDistance(livePoints);
  const area = polygonArea(livePoints);
  const searchOpen = searchActive && query.trim().length >= 3;
  const toggleSources = () => {
    setSearchActive(false);
    walk.setOpen(false);
    setSources(searchOpen || !sources);
    setLayers(false);
    setMeasure(null);
    setPoints([]);
    setMeasurementFinished(false);
  };
  const selectionTitle =
    selection?.kind === "company"
      ? detail?.company?.name || selection.id
      : detail?.address?.label || selection?.id;
  const returnToSelection = () => {
    walk.setOpen(false);
    setSearchActive(false);
    setLayers(false);
    setSources(false);
    setMeasure(null);
    setPoints([]);
    setMeasurementFinished(false);
  };
  const sidebar = useRef<HTMLDivElement>(null);
  const sidebarScroll = useRef<Record<string, number>>({});
  const sidebarView = walk.open
    ? "walk"
    : layers
      ? "layers"
      : sources
        ? "sources"
        : measure
          ? "measure"
          : selection
            ? `${selection.kind}:${selection.id}`
            : place
              ? `place:${place.lng}:${place.lat}`
              : "empty";
  useLayoutEffect(() => {
    if (sidebar.current && !searchOpen)
      sidebar.current.scrollTop = sidebarScroll.current[sidebarView] ?? 0;
  }, [sidebarView, searchOpen]);
  const mobilityOnly =
    !place &&
    !object?.parcel &&
    !object?.building &&
    Object.keys(overlayDetails).length > 0 &&
    Object.keys(overlayDetails).every(
      (kind) => isMobilityLayer(kind) || isCommunityLayer(kind),
    );
  const ObjectDetails = mobilityOnly ? "div" : "details";
  return (
    <MapInfoProvider>
      <main
        id="main"
        className={`map-page${framed ? " map-page--framed" : ""}${historyCamera ? " map-page--history" : ""}`}
        ref={root}
        aria-label="Latvijas adreses un uzņēmumi kartē"
      >
        <div
          ref={canvas}
          className="map-canvas"
          inert={!!historyCamera}
          aria-hidden={historyCamera ? true : undefined}
        />
        {historyCamera && historySidebar && (
          <MapTimeMachine
            initialCamera={historyCamera}
            sidebar={historySidebar}
            onClose={closeHistory}
          />
        )}
        {!ready && !mapError && (
          <div className="map-loading" role="status">
            Ielādē karti…
          </div>
        )}
        {(mapError || (layerError && !layers)) && (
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
        <div
          className="map-command-panel"
          data-searching={searchOpen || undefined}
        >
          <div className="map-search-panel">
            <div className="map-search-box">
              <MapHoverSurface
                selectionKey={kind}
                className="map-search-types"
                aria-label="Meklēšanas veids"
              >
                <button
                  aria-pressed={kind === "address"}
                  onClick={() => {
                    setKind("address");
                    setSearchActive(true);
                  }}
                >
                  Adreses
                </button>
                <button
                  aria-pressed={kind === "company"}
                  onClick={() => {
                    setKind("company");
                    setSearchActive(true);
                  }}
                >
                  Uzņēmumi
                </button>
              </MapHoverSurface>
              <div className="map-search-input">
                <Search size={19} />
                <input
                  aria-label={
                    kind === "address"
                      ? "Meklēt adresi kartē"
                      : "Meklēt uzņēmumu kartē"
                  }
                  placeholder={
                    kind === "address"
                      ? "Meklē adresi…"
                      : "Nosaukums vai reģistrācijas numurs…"
                  }
                  value={query}
                  onFocus={() => setSearchActive(true)}
                  onClick={() => setSearchActive(true)}
                  onChange={(event) => {
                    setQuery(event.target.value);
                    setSearchActive(true);
                  }}
                  onKeyDown={(event) => {
                    if (event.key === "Escape") setSearchActive(false);
                    if (event.key === "Enter") {
                      if (searchOpen && items[0]) choose(items[0]);
                      else setSearchActive(true);
                    }
                  }}
                />
                {query && (
                  <button
                    aria-label="Notīrīt meklējumu"
                    onClick={() => setQuery("")}
                  >
                    <X size={17} />
                  </button>
                )}
              </div>
            </div>
          </div>
          <MapHoverSurface
            selectionKey={`${!!historyCamera}:${layers}:${measure}:${sources}:${walk.open}`}
            className="map-tools map-tools--history"
          >
            <button
              aria-expanded={!historyCamera && layers}
              onClick={() => {
                setHistoryCamera(null);
                setSearchActive(false);
                walk.setOpen(false);
                setLayers(!!historyCamera || searchOpen || !layers);
                setSources(false);
                setMeasure(null);
                setPoints([]);
                setMeasurementFinished(false);
              }}
            >
              <Layers size={17} />
              <span>Slāņi</span>
            </button>
            <button
              aria-pressed={!historyCamera && !!measure}
              onClick={() => {
                setHistoryCamera(null);
                setSearchActive(false);
                setLayers(false);
                setSources(false);
                walk.setOpen(false);
                setMeasure(
                  historyCamera || searchOpen
                    ? (measure ?? "distance")
                    : measure
                      ? null
                      : "distance",
                );
                setPoints([]);
                setMeasurementFinished(false);
              }}
            >
              <Ruler size={17} />
              <span>Mērīt</span>
            </button>
            <button
              aria-pressed={!historyCamera && walk.open}
              onClick={() => {
                setHistoryCamera(null);
                setSearchActive(false);
                setLayers(false);
                setSources(false);
                setMeasure(null);
                setPoints([]);
                if (walk.open && !historyCamera) walk.setOpen(false);
                else
                  walk.activate(
                    place
                      ? [place.lng, place.lat]
                      : detail?.map_point
                        ? [
                            detail.map_point.longitude,
                            detail.map_point.latitude,
                          ]
                        : undefined,
                  );
              }}
            >
              <Footprints size={17} />
              <span>15 min</span>
            </button>
            <button
              onClick={() => (historyCamera ? closeHistory() : openHistory())}
              aria-label="Laika mašīna"
              aria-pressed={!!historyCamera}
              title="Laika mašīna — vietas vēsture"
              disabled={!ready}
            >
              <History size={17} />
              <span>Laika mašīna</span>
            </button>
            {framed && (
              <button
                className="map-mobile-sources"
                aria-label="Dati un avoti"
                aria-expanded={sources}
                onClick={() => {
                  setHistoryCamera(null);
                  toggleSources();
                }}
              >
                <Info size={17} />
                <span>Avoti</span>
              </button>
            )}
          </MapHoverSurface>
          {!historyCamera &&
            framed &&
            selection &&
            (layers || sources || measure || walk.open) &&
            !searchOpen && (
              <button
                className="map-selection-context"
                aria-label={`Atgriezties pie ${selection.kind === "company" ? "uzņēmuma" : "adreses"}: ${selectionTitle}`}
                aria-controls="map-selection-details"
                onClick={returnToSelection}
              >
                <ArrowLeft size={17} aria-hidden="true" />
                <span>
                  <small>
                    Atpakaļ pie{" "}
                    {selection.kind === "company" ? "uzņēmuma" : "adreses"}
                  </small>
                  <strong>{selectionTitle}</strong>
                </span>
              </button>
            )}
          <div className="map-sidebar-body">
            {searchOpen && (
              <MapHoverSurface
                className="map-search-results"
                aria-label="Meklēšanas rezultāti"
                aria-live="polite"
              >
                {searching ? (
                  <p>Meklē…</p>
                ) : searchError ? (
                  <p role="alert">{searchError}</p>
                ) : !items.length ? (
                  <p>Nekas nav atrasts.</p>
                ) : (
                  items.map((item, index) => (
                    <button
                      key={item.code || item.id || index}
                      onClick={() => choose(item)}
                    >
                      <span>{item.label || item.title}</span>
                      {item.description && <small>{item.description}</small>}
                    </button>
                  ))
                )}
              </MapHoverSurface>
            )}
            <div
              className="map-history-sidebar"
              ref={setHistorySidebar}
              hidden={!historyCamera}
              inert={searchOpen}
            />
            <div
              className="map-sidebar-content"
              hidden={!!historyCamera}
              ref={sidebar}
              inert={searchOpen}
              onScroll={(event) => {
                if (!searchOpen)
                  sidebarScroll.current[sidebarView] =
                    event.currentTarget.scrollTop;
              }}
            >
              {layers && (
                <MapInfoProvider>
                  <div className="map-layer-panel map-layer-frame">
                    <MapHoverSurface className="map-layer-scroll">
                      <div className="map-layer-heading">
                        <h2>Kartes slāņi</h2>
                        <button
                          type="button"
                          className="map-clear-layers"
                          disabled={!hasActiveLayers}
                          onClick={clearLayers}
                        >
                          Notīrīt slāņus
                        </button>
                      </div>
                      {layerError && <p role="alert">{layerError}</p>}
                      <h3>Kartes skats</h3>
                      <MapHoverSurface
                        className="map-base-options"
                        aria-label="Kartes fons"
                      >
                        <button
                          aria-pressed={!photo}
                          onClick={() => {
                            setPhoto(false);
                            setLayerError("");
                          }}
                        >
                          <MapLayerIcon kind="streets" /> Ielu karte
                        </button>
                        <button
                          aria-pressed={photo}
                          onClick={() => {
                            setPhoto(true);
                            setLayerError("");
                          }}
                        >
                          <MapLayerIcon kind="photo" /> Foto karte
                        </button>
                      </MapHoverSurface>
                      {photo && buildings3d && (
                        <p className="map-reality-status" role="status">
                          {
                            {
                              off: "",
                              zoom: "3D fotomodelis · tuvini karti",
                              outside: "Šeit pieejamas vienkāršotas 3D ēkas",
                              loading: "Ielādē 3D fotomodeli…",
                              ready: "3D fotomodelis · GEO RĪGA",
                              error:
                                "3D fotomodelis nav pieejams — rāda vienkāršotas ēkas",
                            }[realityStatus]
                          }
                        </p>
                      )}
                      {photo && buildings3d && (
                        <MapInfoItem
                          title="3D fotomodelis · avots un detalizācija"
                          order={11}
                        >
                          <p>
                            GEO RĪGA realitātes modelis pieejamajās Rīgas
                            teritorijās. Ģeometrija sagatavota kartes
                            koordinātēs; attēli optimizēti ātrākai ielādei.
                            Detalizācija mainās atbilstoši skatam.
                          </p>
                          <a
                            href="https://georiga.eu/atvertie-dati/lidar-punktu-makonis/"
                            target="_blank"
                            rel="noreferrer"
                          >
                            GEO RĪGA · Rīgas valstspilsētas pašvaldība
                          </a>
                          <p>
                            <a
                              href="https://creativecommons.org/licenses/by/4.0/"
                              target="_blank"
                              rel="noreferrer"
                            >
                              CC BY 4.0
                            </a>
                          </p>
                        </MapInfoItem>
                      )}
                      <MapInfoItem
                        title={
                          photo
                            ? "Foto karte · avots un uzņemšanas laiks"
                            : "Ielu karte · avots"
                        }
                        order={10}
                      >
                        <p>
                          {photo
                            ? PHOTO_MAP.description
                            : "Ielas un vietvārdi · OpenStreetMap"}
                        </p>
                        <a
                          href={
                            photo
                              ? PHOTO_MAP.sourceUrl
                              : "https://www.openstreetmap.org/copyright"
                          }
                          target="_blank"
                          rel="noreferrer"
                        >
                          Datu avots ↗
                        </a>
                      </MapInfoItem>
                      <label>
                        <input
                          type="checkbox"
                          checked={buildings3d}
                          onChange={(e) => setBuildings3d(e.target.checked)}
                        />
                        <MapLayerIcon kind="buildings3d" />
                        <span>{photo ? "3D fotomodelis" : "3D ēkas"}</span>
                      </label>
                      <h3>Kadastrs</h3>
                      <label>
                        <input
                          type="checkbox"
                          checked={parcels}
                          onChange={(e) => {
                            setLayerError("");
                            setParcels(e.target.checked);
                          }}
                        />{" "}
                        <MapLayerIcon kind="parcels" />
                        <span>Zemes vienības</span>
                      </label>
                      <label>
                        <input
                          type="checkbox"
                          checked={buildings}
                          onChange={(e) => {
                            setLayerError("");
                            setBuildings(e.target.checked);
                          }}
                        />{" "}
                        <MapLayerIcon kind="buildings" />
                        <span>Ēkas</span>
                      </label>
                      <input
                        className="map-layer-search"
                        type="search"
                        aria-label="Meklēt slāni"
                        placeholder="Meklē slāni…"
                        value={layerQuery}
                        onChange={(event) => setLayerQuery(event.target.value)}
                      />
                      {(!layerQuery ||
                        "cenu karte darījumu cenas price".includes(
                          layerQuery.toLocaleLowerCase("lv"),
                        )) &&
                        priceMapControl}
                      {layerGroups.map((group) => {
                        const matching = overlayKinds.filter(
                          (kind) =>
                            (!RIGA_NOISE_KINDS.some(
                              (noise) => noise === kind,
                            ) ||
                              kind === "noiseRiga") &&
                            (!INTERNET_KINDS.some((item) => item === kind) ||
                              kind === "internetCoverage") &&
                            MAP_LAYERS[kind].group === group &&
                            `${MAP_LAYERS[kind].label} ${group} ${kind === "noiseRiga" ? RIGA_NOISE_SOURCES.map((source) => source.label).join(" ") + " nakts diennakts troksnis" : ""}`
                              .toLocaleLowerCase("lv")
                              .includes(layerQuery.toLocaleLowerCase("lv")),
                        );
                        if (!matching.length) return null;
                        return (
                          <section className="map-layer-group" key={group}>
                            <h3>{group}</h3>
                            {matching.map((kind) => {
                              if (kind === "internetCoverage")
                                return (
                                  <MapInternetControl
                                    key={kind}
                                    layers={overlays}
                                    onChange={setOverlays}
                                    zoom={zoom}
                                  />
                                );
                              if (kind === "noiseRiga")
                                return (
                                  <MapNoiseControl
                                    key={kind}
                                    layers={overlays}
                                    onChange={(next) => {
                                      setLayerError("");
                                      setOverlays(next);
                                    }}
                                  />
                                );
                              const layer = MAP_LAYERS[kind];
                              return (
                                <div key={kind} className="map-layer-option">
                                  <label>
                                    <input
                                      type="checkbox"
                                      checked={!!overlays[kind]}
                                      onChange={(event) => {
                                        setLayerError("");
                                        setOverlays((previous) => ({
                                          ...previous,
                                          [kind]: event.target.checked,
                                        }));
                                      }}
                                    />
                                    <MapLayerIcon kind={kind} />
                                    <span className="map-layer-name">
                                      {layer.label}
                                    </span>
                                  </label>
                                  {overlays[kind] && zoom < layer.minzoom && (
                                    <p className="map-caption">
                                      Pietuvini karti, lai redzētu šo slāni.
                                    </p>
                                  )}
                                  {overlays[kind] &&
                                    zoom >= layer.minzoom &&
                                    pointLayerStatus[kind] && (
                                      <p className="map-caption" role="status">
                                        {pointLayerStatus[kind]}
                                      </p>
                                    )}
                                  {isMobilityLayer(kind) &&
                                    overlays[kind] &&
                                    mobilityMetadata[kind] && (
                                      <p className="map-caption map-mobility-count">
                                        {mobilitySummary(
                                          mobilityMetadata[kind],
                                        )}
                                      </p>
                                    )}
                                  {kind === "publicTransport" &&
                                    overlays[kind] && (
                                      <div className="map-mobility-legend">
                                        <div>
                                          {TRANSIT_MODES.map((mode) => (
                                            <span key={mode.type}>
                                              <i
                                                style={{
                                                  background: mode.color,
                                                }}
                                                aria-hidden="true"
                                              />
                                              {mode.label}
                                            </span>
                                          ))}
                                        </div>
                                        {mobilityMetadata[kind]?.bounds && (
                                          <button
                                            className="map-source-link"
                                            onClick={() => {
                                              const [west, south, east, north] =
                                                mobilityMetadata[kind].bounds!;
                                              map.current?.fitBounds(
                                                [
                                                  [west, south],
                                                  [east, north],
                                                ],
                                                {
                                                  padding: 40,
                                                  duration: 700,
                                                  maxZoom: 12,
                                                },
                                              );
                                            }}
                                          >
                                            Rādīt Rīgas maršrutus ↗
                                          </button>
                                        )}
                                      </div>
                                    )}
                                  {isCommunityLayer(kind) && overlays[kind] && (
                                    <MapCommunityLegend
                                      kind={kind}
                                      metadata={communityMetadata[kind]}
                                      onLocate={() => {
                                        const bounds =
                                          communityMetadata[kind]?.bounds;
                                        if (bounds)
                                          map.current?.fitBounds(
                                            [
                                              [bounds[0], bounds[1]],
                                              [bounds[2], bounds[3]],
                                            ],
                                            {
                                              padding: 40,
                                              duration: 700,
                                              maxZoom: 12,
                                            },
                                          );
                                        else
                                          map.current?.easeTo({
                                            center: [24.12, 56.96],
                                            zoom: 11,
                                            duration: 700,
                                          });
                                      }}
                                    />
                                  )}
                                  {kind === "heatTariffs" && overlays[kind] && (
                                    <div
                                      className="map-tariff-legend"
                                      aria-label="Siltuma tarifi, eiro par megavatstundu"
                                    >
                                      <div
                                        className="map-tariff-scale"
                                        aria-hidden="true"
                                      />
                                      <div>
                                        <span>&lt;70</span>
                                        <span>70–90</span>
                                        <span>90–110</span>
                                        <span>110–130</span>
                                        <span>130+</span>
                                      </div>
                                      <small>€/MWh · pelēks — nav datu</small>
                                    </div>
                                  )}
                                  {overlays[kind] && (
                                    <MapInfoItem
                                      title={`${layer.label} · apzīmējumi un avots`}
                                      order={30}
                                    >
                                      <p>
                                        {kind === "forestStands" &&
                                        vectorOverlays.has(kind)
                                          ? "VMD Meža valsts reģistra inventarizētās zemes visā Latvijā, tostarp mežaudzes, izcirtumi un purvi. Inventarizācija neapliecina pašreizējo koku segumu vai ciršanas atļauju."
                                          : layer.description}
                                      </p>
                                      {isCommunityLayer(kind) && (
                                        <MapCommunitySource
                                          kind={kind}
                                          metadata={communityMetadata[kind]}
                                        />
                                      )}
                                      {isMobilityLayer(kind) && (
                                        <MapMobilityInfo
                                          kind={kind}
                                          metadata={mobilityMetadata[kind]}
                                        />
                                      )}
                                      {layer.legendUrl &&
                                        !(
                                          kind === "forestStands" &&
                                          vectorOverlays.has(kind)
                                        ) &&
                                        (layer.group !==
                                          "Teritorijas plānojums" ||
                                          zoom >= 13) && (
                                          <div className="map-layer-legend">
                                            <img
                                              src={layer.legendUrl}
                                              alt={`${layer.label}: apzīmējumi`}
                                              loading="lazy"
                                            />
                                          </div>
                                        )}
                                      {!isMobilityLayer(kind) &&
                                        !isCommunityLayer(kind) && (
                                          <a
                                            href={
                                              vectorMetadata[kind]?.sourceUrl ??
                                              layer.sourceUrl
                                            }
                                            target="_blank"
                                            rel="noreferrer"
                                          >
                                            Datu avots ↗
                                          </a>
                                        )}
                                    </MapInfoItem>
                                  )}
                                </div>
                              );
                            })}
                          </section>
                        );
                      })}
                      <MapInfoItem
                        title="Kartes dati · pārklājums un precizitāte"
                        order={80}
                      >
                        <p>
                          Slāņa tukša vieta nav apliecinājums, ka nav risku vai
                          ierobežojumu. Mērījumi ir aptuveni. Kartes kontūras
                          neaizstāj zemes robežu plānu.
                        </p>
                        <button
                          className="map-source-link"
                          onClick={() => {
                            setLayers(false);
                            setSources(true);
                          }}
                        >
                          Visi kartes datu avoti ↗
                        </button>
                      </MapInfoItem>
                      <MapInfoFooter />
                    </MapHoverSurface>
                  </div>
                </MapInfoProvider>
              )}
              {walk.panel}
              {measure && (
                <section className="map-measure-panel" aria-label="Mērījums">
                  <div className="map-search-types">
                    <button
                      aria-pressed={measure === "distance"}
                      onClick={() => setMeasure("distance")}
                    >
                      Attālums
                    </button>
                    <button
                      aria-pressed={measure === "area"}
                      onClick={() => setMeasure("area")}
                    >
                      Platība
                    </button>
                    <button
                      aria-label="Beigt mērīt"
                      onClick={() => {
                        setMeasure(null);
                        setPoints([]);
                        setMeasurementFinished(false);
                      }}
                    >
                      <X size={16} />
                    </button>
                  </div>
                  <div className="map-measure-result">
                    <strong>
                      {!Number.isFinite(
                        measure === "distance" ? distance : area,
                      )
                        ? "—"
                        : measure === "distance"
                          ? distance < 1000
                            ? `${format.format(distance)} m`
                            : `${format.format(distance / 1000)} km`
                          : area < 10000
                            ? `${format.format(area)} m²`
                            : `${format.format(area / 10000)} ha`}
                    </strong>
                    <button
                      className="map-measure-finish"
                      disabled={
                        !measurementFinished &&
                        points.length < (measure === "area" ? 3 : 2)
                      }
                      onClick={() => {
                        if (measurementFinished) {
                          setPoints([]);
                          setPreviewPoint(null);
                          setMeasurementFinished(false);
                        } else finishMeasurement();
                      }}
                    >
                      {measurementFinished ? "Jauns mērījums" : "Pabeigt"}
                    </button>
                  </div>
                  <div className="map-measure-footer">
                    <button
                      className="map-measure-undo"
                      disabled={!points.length}
                      onClick={() => {
                        setMeasurementFinished(false);
                        setPreviewPoint(null);
                        setPoints((p) => p.slice(0, -1));
                      }}
                    >
                      <Undo2 size={15} /> Atcelt pēdējo
                    </button>
                  </div>
                  <p className="map-measure-hint">
                    {measurementFinished
                      ? "Aptuvens mērījums."
                      : points.length < (measure === "area" ? 3 : 2)
                        ? `Atzīmē vēl ${(measure === "area" ? 3 : 2) - points.length} ${(measure === "area" ? 3 : 2) - points.length === 1 ? "punktu" : "punktus"} kartē.`
                        : measure === "area"
                          ? "Vari arī noslēgt laukumu, spiežot pirmo punktu."
                          : "Spied Pabeigt, lai saglabātu mērījumu kartē."}
                  </p>
                </section>
              )}
              {place &&
                !selection &&
                !(object || objectBusy || objectError) && (
                  <section
                    className="map-detail-panel map-place-panel"
                    hidden={
                      framed && (layers || sources || !!measure || walk.open)
                    }
                    aria-label="Vietas analīze"
                  >
                    <button
                      className="map-panel-close"
                      aria-label="Aizvērt vietas analīzi"
                      onClick={() => setPlace(null)}
                    >
                      <X size={18} />
                    </button>
                    <button
                      className="map-history-shortcut"
                      onClick={openHistory}
                    >
                      <History size={15} />
                      Apskatīt vietas vēsturi
                    </button>
                    <MapPropertyContext
                      point={place}
                      onSelectionChange={setPropertyFeature}
                    />
                    <MapInfoFooter />
                  </section>
                )}
              {(object || objectBusy || objectError) && !selection && (
                <section
                  className="map-detail-panel"
                  hidden={
                    framed && (layers || sources || !!measure || walk.open)
                  }
                  aria-label="Informācija par vietu"
                >
                  <button
                    className="map-panel-close"
                    aria-label="Aizvērt kadastra objektu"
                    onClick={() => {
                      inspectRequest.current?.abort();
                      inspectRequest.current = null;
                      setObject(null);
                      setPropertyFeature(null);
                      setPlace(null);
                      setOverlayDetails({});
                      setObjectBusy(false);
                      setObjectError("");
                    }}
                  >
                    <X size={18} />
                  </button>
                  {place ? (
                    <>
                      <button
                        className="map-history-shortcut"
                        onClick={openHistory}
                      >
                        <History size={15} />
                        Apskatīt vietas vēsturi
                      </button>
                      <MapPropertyContext
                        point={place}
                        onSelectionChange={setPropertyFeature}
                      />
                    </>
                  ) : (
                    <span className="map-eyebrow">Informācija par vietu</span>
                  )}
                  <ObjectDetails
                    className="map-legacy"
                    {...(!mobilityOnly ? { open: !place } : {})}
                  >
                    {!mobilityOnly && <summary>Kadastra un slāņu dati</summary>}
                    {objectBusy && <p role="status">Ielādē objekta datus…</p>}
                    {objectError && <p role="alert">{objectError}</p>}
                    {object?.parcel && (
                      <>
                        <h1>Zemes vienība</h1>
                        <dl className="map-object-facts">
                          <dt>Apzīmējums</dt>
                          <dd>
                            {String(
                              object.parcel.nationalcadastralreference || "—",
                            )}
                          </dd>
                          <dt>Platība</dt>
                          <dd>
                            {object.parcel.areavalue == null
                              ? "—"
                              : `${format.format(Number(object.parcel.areavalue))} m²`}
                          </dd>
                        </dl>
                        <p className="map-caption">
                          {object.parcel.source_geometry_date
                            ? "Ģeometrijas aktualizācija: "
                            : "Ieraksta versija: "}
                          {String(
                            object.parcel.source_geometry_date ||
                              object.parcel.beginlifespanversion ||
                              "nav norādīta",
                          ).slice(0, 10)}
                        </p>
                      </>
                    )}
                    {object?.building && (
                      <>
                        <h1>{String(object.building.name || "Ēka")}</h1>
                        <dl className="map-object-facts">
                          <dt>Apzīmējums</dt>
                          <dd>
                            {String(
                              object.building.cadastral_reference ||
                                object.building.inspireid ||
                                "—",
                            )}
                          </dd>
                          {buildingFacts(object.building).map((fact) => (
                            <Fragment key={fact.label}>
                              <dt>{fact.label}</dt>
                              <dd>{fact.value}</dd>
                            </Fragment>
                          ))}
                        </dl>
                        <p className="map-caption">
                          {object.building.source_geometry_date
                            ? "Ģeometrijas aktualizācija: "
                            : "Ieraksta versija: "}
                          {String(
                            object.building.source_geometry_date ||
                              object.building.beginlifespanversion ||
                              "nav norādīta",
                          ).slice(0, 10)}
                        </p>
                      </>
                    )}
                    {object?.building && (
                      <MapBuildingEnergy
                        designation={String(
                          object.building.cadastral_reference ||
                            object.building.inspireid ||
                            "",
                        )}
                      />
                    )}
                    {overlayKinds
                      .filter((kind) => overlayDetails[kind])
                      .map((kind) => {
                        const result = overlayDetails[kind]!;
                        return (
                          <section className="map-object-section" key={kind}>
                            <h2>{MAP_LAYERS[kind].label}</h2>
                            {kind === "heatTariffs" &&
                              result.items.length === 1 && (
                                <p className="map-caption">
                                  Nav droši piesaistītu tarifu datu. Tas
                                  nenozīmē, ka nav centralizētās apkures.
                                </p>
                              )}
                            {kind === "publicTransport" &&
                            result.items.length ? (
                              <MapTransitResults items={result.items} />
                            ) : result.items.length ? (
                              result.items.map((item) => (
                                <div
                                  key={item.id}
                                  className="map-planning-record"
                                >
                                  {(!isMobilityLayer(kind) ||
                                    item.title !== MAP_LAYERS[kind].label) && (
                                    <h3>{item.title}</h3>
                                  )}
                                  <dl className="map-object-facts">
                                    {item.facts
                                      .filter(
                                        (fact) =>
                                          kind !== "heatTariffs" ||
                                          ![
                                            "SPRK publikācija",
                                            "VZD robežu versija",
                                            "Tarifa tvērums",
                                          ].includes(fact.label),
                                      )
                                      .map((fact) => (
                                        <Fragment key={fact.label}>
                                          <dt>{fact.label}</dt>
                                          <dd>{fact.value}</dd>
                                        </Fragment>
                                      ))}
                                  </dl>
                                  {item.url && (
                                    <a
                                      className="map-source-link"
                                      href={item.url}
                                      target="_blank"
                                      rel="noreferrer"
                                    >
                                      {kind === "publicTransport"
                                        ? "Atvērt kustības sarakstu ↗"
                                        : isMobilityLayer(kind)
                                          ? "Atvērt OpenStreetMap ↗"
                                          : "Atvērt dokumentu ↗"}
                                    </a>
                                  )}
                                </div>
                              ))
                            ) : (
                              <p className="map-caption">
                                Šajā kartes punktā avots ierakstus neatgrieza.
                              </p>
                            )}
                            {result.limited && (
                              <p className="map-caption">
                                Parādīta daļa ierakstu. Pilnu informāciju
                                pārbaudi avotā.
                              </p>
                            )}
                            {isCommunityLayer(kind) && (
                              <MapInfoItem
                                title={`${MAP_LAYERS[kind].label} · avots un precizitāte`}
                                order={70}
                              >
                                <p>{MAP_LAYERS[kind].description}</p>
                                <MapCommunitySource
                                  kind={kind}
                                  metadata={communityMetadata[kind]}
                                />
                              </MapInfoItem>
                            )}
                            {isMobilityLayer(kind) && (
                              <MapInfoItem
                                title={`${MAP_LAYERS[kind].label} · avots un aktualitāte`}
                                order={70}
                              >
                                <p>{MAP_LAYERS[kind].description}</p>
                                <MapMobilityInfo
                                  kind={kind}
                                  metadata={mobilityMetadata[kind]}
                                />
                              </MapInfoItem>
                            )}
                            {kind === "heatTariffs" && (
                              <MapInfoItem
                                title="Siltuma tarifi · teritorijas un krāsu skala"
                                order={70}
                              >
                                <p>{MAP_LAYERS.heatTariffs.description}</p>
                                {result.items[0]?.facts
                                  .filter((fact) =>
                                    [
                                      "SPRK publikācija",
                                      "VZD robežu versija",
                                    ].includes(fact.label),
                                  )
                                  .map((fact) => (
                                    <p key={fact.label}>
                                      {fact.label}: {fact.value}
                                    </p>
                                  ))}
                                <a
                                  href="https://data.gov.lv/dati/dataset/varis-atvertie-dati/resource/b643b1b3-223f-4394-9beb-18524f8b0b82"
                                  target="_blank"
                                  rel="noreferrer"
                                >
                                  Teritoriju robežas · VZD ↗
                                </a>
                              </MapInfoItem>
                            )}
                            {!isMobilityLayer(kind) &&
                              !isCommunityLayer(kind) && (
                                <a
                                  className="map-source-link"
                                  href={
                                    vectorMetadata[kind]?.sourceUrl ??
                                    MAP_LAYERS[kind].sourceUrl
                                  }
                                  target="_blank"
                                  rel="noreferrer"
                                >
                                  Datu avots ↗
                                </a>
                              )}
                          </section>
                        );
                      })}
                    {object &&
                      !objectBusy &&
                      !object.parcel &&
                      !object.building &&
                      !Object.keys(overlayDetails).length &&
                      !objectError && (
                        <p>
                          Šajā punktā ieslēgtajos slāņos objekts nav atrasts.
                        </p>
                      )}
                    {!mobilityOnly && (
                      <p className="map-caption">
                        Avota dati var būt senāki par aktuālo situāciju.
                        Kontūras neaizstāj robežu plānu.
                      </p>
                    )}
                    {(object?.parcel || object?.building) && (
                      <a
                        className="map-source-link"
                        href={
                          vectorCadastre
                            ? "https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atverti-telpiskie-dati"
                            : "https://www.vzd.gov.lv/lv/inspire"
                        }
                        target="_blank"
                        rel="noreferrer"
                      >
                        VZD · CC BY 4.0 ↗
                      </a>
                    )}
                  </ObjectDetails>
                  <MapInfoFooter />
                </section>
              )}
              {selection && (
                <section
                  id="map-selection-details"
                  className="map-detail-panel"
                  hidden={
                    framed && (layers || sources || !!measure || walk.open)
                  }
                  aria-label={
                    selection.kind === "company"
                      ? "Izvēlētais uzņēmums"
                      : "Izvēlētā adrese"
                  }
                  aria-busy={loading}
                >
                  <button
                    className="map-panel-close"
                    aria-label={
                      selection.kind === "company"
                        ? "Aizvērt uzņēmuma informāciju"
                        : "Aizvērt adreses informāciju"
                    }
                    onClick={closeDetail}
                  >
                    <X size={18} />
                  </button>
                  <span className="map-eyebrow">
                    {selection.kind === "company" ? "Uzņēmums" : "Adrese"}
                  </span>
                  <h1>
                    {(selection.kind === "company" && detail?.company?.name) ||
                      detail?.address?.label ||
                      detail?.company?.address ||
                      "Ielādē adresi…"}
                  </h1>
                  {detail?.map_point && (
                    <button
                      className="map-history-shortcut"
                      onClick={openHistory}
                    >
                      <History size={15} />
                      Apskatīt vietas vēsturi
                    </button>
                  )}
                  {selection.kind === "company" && detail?.company?.name && (
                    <p className="map-caption">
                      Juridiskā adrese:{" "}
                      {detail.address?.label || detail.company.address}
                    </p>
                  )}
                  {detailError && (
                    <p role="alert">
                      {detailError}{" "}
                      <button onClick={() => setAttempt((n) => n + 1)}>
                        Mēģināt vēlreiz
                      </button>
                    </p>
                  )}
                  {detail && (
                    <>
                      {!detail.map_point && (
                        <p>Oficiālo adreses punktu nevarējām apstiprināt.</p>
                      )}
                      {selection.kind === "company" && (
                        <Link
                          className="map-profile-link"
                          href={`/company/${selection.id}`}
                        >
                          Uzņēmuma profils <ArrowUpRight size={15} />
                        </Link>
                      )}
                      {detail.map_point && (
                        <MapPropertyContext
                          point={{
                            lng: detail.map_point.longitude,
                            lat: detail.map_point.latitude,
                          }}
                          preferParcel
                          onSelectionChange={setPropertyFeature}
                        />
                      )}
                      <PlaceUtilities
                        address={
                          detail.address?.label || detail.company?.address
                        }
                      />
                      {!propertyFeature &&
                        detail.registered_companies.total > 0 && (
                          <details className="map-address-companies">
                            <summary>
                              {detail.registered_companies.total}{" "}
                              {selection.kind === "company"
                                ? detail.registered_companies.total === 1
                                  ? "cits uzņēmums šajā adresē"
                                  : "citi uzņēmumi šajā adresē"
                                : detail.registered_companies.total === 1
                                  ? "uzņēmums šajā adresē"
                                  : "uzņēmumi šajā adresē"}
                            </summary>
                            <ScrollResults
                              label="Adresē reģistrētie uzņēmumi"
                              className="map-company-list"
                              hasMore={
                                detail.registered_companies.has_more ??
                                (detail.registered_companies.items.length <
                                  detail.registered_companies.total &&
                                  detail.registered_companies.items.length <
                                    100000)
                              }
                              loading={loading}
                              error={detailError}
                              resetKey={`${selection.kind}:${selection.id}`}
                              onLoadMore={() => {
                                if (!loading) {
                                  setLoading(true);
                                  if (detailError) setAttempt((n) => n + 1);
                                  else
                                    setOffset(
                                      detail.registered_companies.next_offset ??
                                        detail.registered_companies.items
                                          .length,
                                    );
                                }
                              }}
                            >
                              {detail.registered_companies.items.map(
                                (company) => (
                                  <Link
                                    key={company.registration_number}
                                    href={`/company/${company.registration_number}`}
                                  >
                                    <span>{company.name}</span>
                                    <small>
                                      {company.registration_number} ·{" "}
                                      {company.status === "active"
                                        ? "Aktīvs"
                                        : "Neaktīvs"}
                                    </small>
                                  </Link>
                                ),
                              )}
                            </ScrollResults>
                          </details>
                        )}
                      {detail.registered_companies.limited && (
                        <p className="map-caption">
                          Sasniegta saraksta robeža. Pārējos uzņēmumus atrodi
                          uzņēmumu meklēšanā.
                        </p>
                      )}
                      <MapInfoItem
                        title="Juridiskā adrese · saistība un avots"
                        order={60}
                      >
                        <p className="map-caption">
                          Juridiskā adrese neapliecina īpašumtiesības vai
                          darbības vietu.
                        </p>
                        {detail.source && (
                          <a
                            className="map-source-link"
                            href={detail.source.url}
                            target="_blank"
                            rel="noreferrer"
                          >
                            {detail.source.publisher} · {detail.source.licence}{" "}
                            ↗
                          </a>
                        )}
                      </MapInfoItem>
                    </>
                  )}
                  <MapInfoFooter />
                </section>
              )}
              {sources && (
                <section className="map-sources-panel">
                  <h2>Dati un avoti</h2>
                  <p>
                    <a
                      href={PHOTO_MAP.sourceUrl}
                      target="_blank"
                      rel="noreferrer"
                    >
                      VersaTiles foto karte
                    </a>{" "}
                    — Latvijā LĢIA 2016–2018 aerofoto, CC BY 4.0. Ārpus Latvijas
                    attēlu avoti un uzņemšanas laiks atšķiras.
                  </p>
                  <p>
                    <a
                      href={MAP_LAYERS.zoning.sourceUrl}
                      target="_blank"
                      rel="noreferrer"
                    >
                      TAPIS
                    </a>{" "}
                    — zonējums, plānojuma apgrūtinājumi un teritorijas ar
                    īpašiem noteikumiem. Pārbaudi konkrētā dokumenta statusu un
                    noteikumus. Slāņa tukšums neapliecina ierobežojumu
                    neesamību.
                  </p>
                  <p>
                    <a
                      href="https://openfreemap.org/"
                      target="_blank"
                      rel="noreferrer"
                    >
                      OpenFreeMap
                    </a>{" "}
                    un{" "}
                    <a
                      href="https://www.openstreetmap.org/copyright"
                      target="_blank"
                      rel="noreferrer"
                    >
                      OpenStreetMap
                    </a>{" "}
                    — kartes fons.
                  </p>
                  <p>
                    <a
                      href="https://data.gov.lv/dati/dataset/varis-atvertie-dati"
                      target="_blank"
                      rel="noreferrer"
                    >
                      VZD adrešu reģistrs
                    </a>{" "}
                    — oficiālie adrešu punkti, CC BY 4.0. Uzņēmumi piesaistīti
                    pēc UR adreses koda.
                  </p>
                  <p>
                    <a
                      href={
                        vectorCadastre
                          ? "https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atverti-telpiskie-dati"
                          : "https://www.vzd.gov.lv/lv/inspire"
                      }
                      target="_blank"
                      rel="noreferrer"
                    >
                      VZD INSPIRE
                    </a>{" "}
                    — zemes vienību un ēku slāņi, CC BY 4.0. Objekta panelī
                    norādīta ieraksta versija; dati var būt senāki par
                    pašreizējo situāciju.
                  </p>
                  <p>
                    Mērījumi ir aptuveni. Kartes kontūras neaizstāj zemes robežu
                    plānu.
                  </p>
                  <Link href="/sources">Visi datu avoti un aktualitāte ↗</Link>
                  <Link href="/privacy">Privātums</Link>
                </section>
              )}
            </div>
          </div>
        </div>
        {!historyCamera &&
          (sources ||
            (!layers &&
              !selection &&
              !place &&
              !object &&
              !objectBusy &&
              !objectError)) && (
            <button
              className="map-about"
              aria-expanded={sources}
              onClick={() => {
                setHistoryCamera(null);
                toggleSources();
              }}
            >
              Dati un avoti
            </button>
          )}
      </main>
    </MapInfoProvider>
  );
}
