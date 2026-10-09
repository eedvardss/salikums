import {
  MAP_OVERLAYS,
  inspectOverlay,
  type MapOverlayKind,
  type OverlayInspection,
} from "./map-overlays";
import {
  NATURE_OVERLAYS,
  inspectNature,
  type NatureOverlayKind,
} from "./map-nature";
import {
  MAP_ENVIRONMENT,
  inspectEnvironment,
  type EnvironmentLayerKind,
} from "./map-environment";
import { INTERNET_LAYERS } from "./map-internet";
import { COMMUNITY_LAYERS } from "./map-community";
import { MOBILITY_LAYERS } from "./map-mobility";
import { PARCEL_LAYERS } from "./map-parcel-lockers";
import { PROPERTY_OVERLAYS } from "./map-property-layers";
import { GEORIGA_LAYERS, inspectGeoriga, isGeorigaLayer } from "./map-georiga";

export type MapLayer = {
  label: string;
  description: string;
  group: string;
  minzoom: number;
  maxzoom?: number;
  bounds?: [number, number, number, number];
  sourceUrl: string;
  attribution: string;
  tileUrl?: string;
  legendUrl?: string;
  inspectable?: boolean;
  /** geojson: browser-loaded data; vector: local vector tiles only (no raster fallback). */
  type?: "geojson" | "vector";
  dataUrl?: string;
  dataScope?: "national";
  color?: string;
};

export const MAP_LAYERS: Record<string, MapLayer> = {
  ...MAP_OVERLAYS,
  ...MAP_ENVIRONMENT,
  ...NATURE_OVERLAYS,
  ...PROPERTY_OVERLAYS,
  ...MOBILITY_LAYERS,
  ...COMMUNITY_LAYERS,
  ...PARCEL_LAYERS,
  ...GEORIGA_LAYERS,
  internetCoverage: INTERNET_LAYERS.internetCoverage,
  heatTariffs: {
    type: "geojson",
    label: "Siltuma tarifi",
    group: "Mājokļa izmaksas",
    minzoom: 0,
    dataUrl: "/api/v1/map/utilities/tariff-areas?zoom=13",
    dataScope: "national",
    color: "#a5783d",
    sourceUrl: "https://www.sprk.gov.lv/lv/tarifi-9",
    attribution: "SPRK · VZD CC BY 4.0",
    description:
      "SPRK tarifi piesaistīti VZD pilsētu un pagastu robežām pēc apdzīvotās vietas. Krāsa rāda augstāko publicēto tarifu teritorijā; uzraksts — diapazonu. Pelēks: nav droši piesaistītu datu. Robežas nav siltumtīkla pārklājums un neapliecina ēkas pieslēgumu.",
  },
};

export const MAP_LAYER_KINDS = Object.keys(MAP_LAYERS);
export const MAP_LAYER_GROUPS = [
  ...new Set(MAP_LAYER_KINDS.map((kind) => MAP_LAYERS[kind].group)),
];
/** Layers drawn from GeoJSON data rather than server-rendered raster tiles. */
export const POINT_LAYER_KINDS = MAP_LAYER_KINDS.filter(
  (kind) => MAP_LAYERS[kind].type === "geojson",
);

export function inspectMapLayer(
  kind: string,
  lng: number,
  lat: number,
  signal: AbortSignal,
  zoom = 15,
): Promise<OverlayInspection> {
  if (isGeorigaLayer(kind)) return inspectGeoriga(kind, lng, lat, zoom, signal);
  if (kind === "internetCoverage")
    return fetch(`/api/v1/map/internet/inspect/${kind}?lng=${lng}&lat=${lat}`, {
      signal,
    }).then(async (response) => {
      if (!response.ok)
        throw new Error("Ātruma datus pašlaik neizdevās pārbaudīt.");
      return response.json();
    });
  if (kind in MAP_OVERLAYS)
    return inspectOverlay(kind as MapOverlayKind, lng, lat, signal);
  if (kind in NATURE_OVERLAYS)
    return inspectNature(kind as NatureOverlayKind, lng, lat, signal);
  if (kind in MAP_ENVIRONMENT)
    return inspectEnvironment(kind as EnvironmentLayerKind, lng, lat, signal);
  return Promise.reject(new Error("Šim slānim nav punkta vaicājuma"));
}
