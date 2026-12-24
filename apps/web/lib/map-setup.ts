import * as maplibregl from "maplibre-gl";
import {
  absolutizeStyle,
  BASE_STYLE_URL,
  firstLabelLayerId,
} from "./map-basemap";
import { MAP_LAYERS, MAP_LAYER_KINDS } from "./map-catalog";
import { installRasterCadastre } from "./map-cadastre-layers";
import { installCommunityLayers, isCommunityLayer } from "./map-community";
import {
  contourLayerSpecs,
  GEORIGA_ATTRIBUTION,
  RELIEF_BOUNDS,
  RELIEF_CONTOUR_TILES,
} from "./map-georiga-3d";
import { photoMapSource } from "./map-imagery";
import { INTERNET_KINDS } from "./map-internet";
import { LATVIA_TILE_BOUNDS } from "./map-layers";
import {
  installMapMarkerLayer,
  registerMapMarkerIcons,
} from "./map-marker-icons";
import { installTransitLayers } from "./map-mobility";
import {
  installParcelLockerLayers,
  isParcelLayer,
  PARCEL_SOURCE_OPTIONS,
} from "./map-parcel-lockers";
import { pointLayerPaint } from "./map-point-presentation";
import { HILLSHADE_KINDS, isRuralLayer } from "./map-rural";
import { tariffAreaPaint } from "./map-tariff-areas";

type MapCamera = {
  center: [number, number];
  zoom: number;
  bearing: number;
  pitch: number;
};

const EMPTY_COLLECTION: GeoJSON.FeatureCollection = {
  type: "FeatureCollection",
  features: [],
};
const SELECTION_COLOR = "#186952";
/** Create the explorer's base map; throws when the browser cannot render it. */
export function createExplorerMap(
  container: HTMLElement,
  camera: MapCamera,
): maplibregl.Map {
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
  const map = new maplibregl.Map({
    container,
    ...camera,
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
      "AttributionControl.ToggleAttribution": "Kartes datu avoti",
    },
  });
  map.setStyle(BASE_STYLE_URL, {
    transformStyle: (_previous, next) =>
      absolutizeStyle(next, window.location.origin),
  });
  return map;
}

function rasterOverlayPaint(
  kind: string,
): maplibregl.RasterLayerSpecification["paint"] {
  // The hillshade carries its own transparency (clear on flat ground).
  if (HILLSHADE_KINDS.includes(kind))
    return { "raster-opacity": 0.95, "raster-fade-duration": 0 };
  // Rural service tiles are transparent drawings; keep them crisp.
  if (isRuralLayer(kind))
    return { "raster-opacity": 0.9, "raster-fade-duration": 0 };
  const zoning = kind === "zoning";
  return {
    "raster-opacity": INTERNET_KINDS.some((item) => item === kind)
      ? 0.85
      : [
          "interpolate",
          ["linear"],
          ["zoom"],
          4,
          zoning ? 0.8 : 0.13,
          8,
          zoning ? 0.85 : 0.2,
          13,
          zoning ? 0.85 : 0.55,
        ],
    "raster-brightness-max": zoning ? 0.8 : 1,
    "raster-saturation": zoning ? 0.3 : 0,
    // Replace the enlarged parent as soon as a sharp detail tile arrives.
    "raster-fade-duration": 0,
  };
}

function installGeoJsonOverlay(map: maplibregl.Map, kind: string) {
  const layer = MAP_LAYERS[kind];
  map.addSource(kind, {
    type: "geojson",
    data: EMPTY_COLLECTION,
    attribution: layer.attribution,
    ...(isParcelLayer(kind) ? PARCEL_SOURCE_OPTIONS : {}),
  });
  if (isCommunityLayer(kind)) installCommunityLayers(map, kind);
  else if (isParcelLayer(kind)) installParcelLockerLayers(map, kind);
  else if (kind === "publicTransport") {
    installTransitLayers(map);
    installMapMarkerLayer(map, kind, { id: `${kind}-stop-icons`, minzoom: 12 });
  } else if (kind === "evCharging" || kind === "fuelStations")
    installMapMarkerLayer(map, kind);
  else if (kind === "heatTariffs") {
    map.addLayer(
      {
        id: kind,
        type: "fill",
        source: kind,
        minzoom: layer.minzoom,
        layout: { visibility: "none" },
        paint: tariffAreaPaint,
      },
      firstLabelLayerId(map),
    );
    map.addLayer({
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
    map.addLayer({
      id: kind,
      type: "circle",
      source: kind,
      minzoom: layer.minzoom,
      layout: { visibility: "none" },
      paint: pointLayerPaint(layer.color),
    });
}

/** The layer a raster overlay is drawn below. */
function rasterOverlayPosition(kind: string, firstLabel?: string) {
  if (INTERNET_KINDS.some((item) => item === kind)) return firstLabel;
  // Ground relief belongs under 3D buildings, like the photo map.
  return HILLSHADE_KINDS.includes(kind) ? "building-3d" : "parcels";
}

function installRasterOverlay(
  map: maplibregl.Map,
  kind: string,
  firstLabel?: string,
) {
  const layer = MAP_LAYERS[kind];
  map.addSource(kind, {
    type: "raster",
    tiles: [layer.tileUrl!],
    tileSize: 256,
    minzoom: layer.minzoom,
    maxzoom: layer.maxzoom ?? 20,
    bounds: layer.bounds ?? LATVIA_TILE_BOUNDS,
    attribution: layer.attribution,
  });
  map.addLayer(
    {
      id: kind,
      type: "raster",
      source: kind,
      minzoom: layer.minzoom,
      layout: { visibility: "none" },
      paint: rasterOverlayPaint(kind),
    },
    rasterOverlayPosition(kind, firstLabel),
  );
}

/** A quiet base keeps addresses and cadastral boundaries readable. */
function quietBaseMap(map: maplibregl.Map) {
  map.setPaintProperty("water", "fill-color", "#dce7e8");
  map.setPaintProperty("park", "fill-color", "#e5ebe2");
  map.setPaintProperty("building", "fill-color", "#e1e5df");
  map.setPaintProperty("building", "fill-outline-color", "#bfc8c0");
}

function installBuildings3d(
  map: maplibregl.Map,
  visible: boolean,
  firstLabel?: string,
) {
  map.addLayer(
    {
      id: "building-3d",
      type: "fill-extrusion",
      source: "openmaptiles",
      "source-layer": "building",
      minzoom: 14,
      layout: { visibility: visible ? "visible" : "none" },
      paint: {
        "fill-extrusion-base": ["coalesce", ["get", "render_min_height"], 0],
        "fill-extrusion-height": ["coalesce", ["get", "render_height"], 0],
        "fill-extrusion-color": "#dce2da",
        "fill-extrusion-opacity": 0.85,
      },
    },
    firstLabel,
  );
}

function installPhotoMap(map: maplibregl.Map) {
  map.addSource("photo-map", photoMapSource());
  map.addLayer(
    {
      id: "photo-map",
      type: "raster",
      source: "photo-map",
      layout: { visibility: "none" },
      paint: { "raster-fade-duration": 0 },
    },
    "building-3d",
  );
}

/** GEO RĪGA DTM contours above the hillshade; shown with the relief overlay. */
function installReliefContours(map: maplibregl.Map, firstLabel?: string) {
  map.addSource("relief-contours", {
    type: "vector",
    tiles: [RELIEF_CONTOUR_TILES],
    minzoom: 13,
    maxzoom: 16,
    bounds: RELIEF_BOUNDS,
    attribution: GEORIGA_ATTRIBUTION,
  });
  const [lines, labels] = contourLayerSpecs("relief-contours");
  map.addLayer(lines as maplibregl.LayerSpecification, "building-3d");
  map.addLayer(labels as maplibregl.LayerSpecification, firstLabel);
}

/** Outlines of the selected object and of one highlighted in a menu. */
function installObjectOutlines(map: maplibregl.Map) {
  map.addSource("selected-object", { type: "geojson", data: EMPTY_COLLECTION });
  map.addLayer({
    id: "selected-fill",
    type: "fill",
    source: "selected-object",
    paint: { "fill-color": SELECTION_COLOR, "fill-opacity": 0.12 },
  });
  map.addLayer({
    id: "selected-outline",
    type: "line",
    source: "selected-object",
    paint: { "line-color": SELECTION_COLOR, "line-width": 2.5 },
  });
  // A highlighted (not selected) object, e.g. a building in the building menu: dashed.
  map.addSource("hover-object", { type: "geojson", data: EMPTY_COLLECTION });
  map.addLayer({
    id: "hover-fill",
    type: "fill",
    source: "hover-object",
    paint: { "fill-color": SELECTION_COLOR, "fill-opacity": 0.08 },
  });
  map.addLayer({
    id: "hover-outline",
    type: "line",
    source: "hover-object",
    paint: {
      "line-color": SELECTION_COLOR,
      "line-width": 2,
      "line-dasharray": [2, 1.5],
    },
  });
}

function installMeasurementLayers(map: maplibregl.Map) {
  map.addSource("measurement", { type: "geojson", data: EMPTY_COLLECTION });
  map.addLayer({
    id: "measure-fill",
    type: "fill",
    source: "measurement",
    filter: ["==", "$type", "Polygon"],
    paint: { "fill-color": SELECTION_COLOR, "fill-opacity": 0.15 },
  });
  map.addLayer({
    id: "measure-line",
    type: "line",
    source: "measurement",
    filter: ["all", ["==", "$type", "LineString"], ["!=", "preview", true]],
    paint: { "line-color": SELECTION_COLOR, "line-width": 3 },
  });
  map.addLayer({
    id: "measure-preview",
    type: "line",
    source: "measurement",
    filter: ["==", "preview", true],
    layout: { "line-cap": "round" },
    paint: {
      "line-color": SELECTION_COLOR,
      "line-width": 3,
      "line-dasharray": [1, 2],
    },
  });
  map.addLayer({
    id: "measure-points",
    type: "circle",
    source: "measurement",
    filter: ["==", "$type", "Point"],
    paint: {
      "circle-radius": 5,
      "circle-color": SELECTION_COLOR,
      "circle-stroke-color": "white",
      "circle-stroke-width": 2,
    },
  });
}

/**
 * Every static source and layer, installed hidden as soon as the style parses.
 * Layers stack in this order, except where one names the layer it goes below.
 */
export function installBaseLayers(map: maplibregl.Map, show3d: boolean) {
  quietBaseMap(map);
  const firstLabel = firstLabelLayerId(map);
  installBuildings3d(map, show3d, firstLabel);
  installPhotoMap(map);
  installRasterCadastre(map);
  registerMapMarkerIcons(map);
  for (const kind of MAP_LAYER_KINDS) {
    const { type } = MAP_LAYERS[kind];
    if (type === "geojson") installGeoJsonOverlay(map, kind);
    // Local vector snapshots install from their manifest (useVectorOverlays).
    else if (type !== "vector") installRasterOverlay(map, kind, firstLabel);
  }
  installReliefContours(map, firstLabel);
  installObjectOutlines(map);
  installMeasurementLayers(map);
}
