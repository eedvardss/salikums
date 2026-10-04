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
import { PROPERTY_OVERLAYS } from "./map-property-layers";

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
  type?: "geojson";
  dataUrl?: string;
  color?: string;
};

export const MAP_LAYERS: Record<string, MapLayer> = {
  ...MAP_OVERLAYS,
  ...MAP_ENVIRONMENT,
  ...NATURE_OVERLAYS,
  ...PROPERTY_OVERLAYS,
  heatTariffs: {
    type: "geojson", label: "Siltuma tarifi", group: "Mājokļa izmaksas", minzoom: 4,
    dataUrl: "/api/v1/map/utilities/tariff-areas", color: "#a5783d",
    sourceUrl: "https://www.sprk.gov.lv/lv/tarifi-9", attribution: "SPRK · VZD CC BY 4.0",
    description: "SPRK tarifi piesaistīti VZD pilsētu un pagastu robežām pēc apdzīvotās vietas. Krāsa rāda augstāko publicēto tarifu teritorijā; uzraksts — diapazonu. Pelēks: nav droši piesaistītu datu. Robežas nav siltumtīkla pārklājums un neapliecina ēkas pieslēgumu.",
  },
};

export function inspectMapLayer(
  kind: string,
  lng: number,
  lat: number,
  signal: AbortSignal,
): Promise<OverlayInspection> {
  if (kind in MAP_OVERLAYS)
    return inspectOverlay(kind as MapOverlayKind, lng, lat, signal);
  if (kind in NATURE_OVERLAYS)
    return inspectNature(kind as NatureOverlayKind, lng, lat, signal);
  if (kind in MAP_ENVIRONMENT)
    return inspectEnvironment(kind as EnvironmentLayerKind, lng, lat, signal);
  return Promise.reject(new Error("Šim slānim nav punkta vaicājuma"));
}
