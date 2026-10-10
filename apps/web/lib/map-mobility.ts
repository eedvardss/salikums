import type { Map, ExpressionSpecification } from "maplibre-gl";
import type { ItemDetail, OverlayInspection } from "./map-overlays";
import { firstLabelLayerId } from "./map-basemap.ts";

const OSM_COPYRIGHT = "https://www.openstreetmap.org/copyright";
const OSM_ATTRIBUTION =
  '<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors · ODbL</a>';
const mobilityLayer = (
  kind: string,
  label: string,
  color: string,
  sourceUrl: string,
  attribution: string,
  description: string,
) => ({
  type: "geojson" as const,
  dataScope: "national" as const,
  label,
  group: "Transports",
  minzoom: 0,
  dataUrl: `/api/v1/map/mobility/${kind}.geojson`,
  color,
  sourceUrl,
  attribution,
  description,
});

export const MOBILITY_LAYERS = {
  publicTransport: mobilityLayer(
    "publicTransport",
    "Rīgas satiksme",
    "#326fa8",
    "https://data.gov.lv/dati/lv/dataset/marsrutu-saraksti-rigas-satiksme-sabiedriskajam-transportam",
    "Rīgas satiksme · CC0",
    "Rīgas satiksmes publicētā GTFS maršrutu un pieturu shēma. Parādīti arī virzienu un reisu varianti; konkrētās dienas kustību pārbaudi sarakstā. Šī nav transportlīdzekļu atrašanās vietu vai pienākšanas laiku tiešraide.",
  ),
  evCharging: mobilityLayer(
    "evCharging",
    "Elektroauto uzlāde",
    "#f3c52c",
    OSM_COPYRIGHT,
    OSM_ATTRIBUTION,
    "OpenStreetMap atzīmētās uzlādes vietas Latvijā. Izslēgtas kā privātas, slēgtas vai automašīnām nepieejamas atzīmētās vietas. Klientu piekļuve norādīta, ja tā zināma. Savienojumi, jauda un darba laiks redzami tikai tad, ja tie ierakstīti avotā. Nav tiešraides par brīvām vietām vai cenām; pārklājums var būt nepilnīgs. Teritorijas objektiem punkts ir avota kontūras centrs.",
  ),
  fuelStations: mobilityLayer(
    "fuelStations",
    "DUS · degvielas uzpilde",
    "#df742b",
    OSM_COPYRIGHT,
    OSM_ATTRIBUTION,
    "OpenStreetMap atzīmētās DUS Latvijā. Izslēgtas kā privātas, slēgtas vai automašīnām nepieejamas atzīmētās vietas. Degvielas veidi un darba laiks redzami tikai tad, ja tie ierakstīti avotā. Nav degvielas cenu tiešraides; pārklājums var būt nepilnīgs. Teritorijas objektiem punkts ir avota kontūras centrs.",
  ),
};

export const TRANSIT_MODES = [
  { type: "3", label: "Autobuss", color: "#a97619" },
  { type: "11", label: "Trolejbuss", color: "#326fa8" },
  { type: "0", label: "Tramvajs", color: "#b34558" },
];
export type MobilityMetadata = {
  count: number;
  routes?: number;
  stops?: number;
  bounds?: [number, number, number, number];
  source: {
    publishedAt?: string;
    updatedAt?: string;
    fetchedAt: string;
    resourceName?: string;
    licence: string;
  };
};
export function isMobilityLayer(
  kind: string,
): kind is keyof typeof MOBILITY_LAYERS {
  return Object.hasOwn(MOBILITY_LAYERS, kind);
}
const count = new Intl.NumberFormat("lv-LV");
export function mobilitySummary(metadata?: MobilityMetadata) {
  if (!metadata) return "";
  return metadata.routes !== undefined && metadata.stops !== undefined
    ? `${count.format(metadata.routes)} maršruti · ${count.format(metadata.stops)} pieturas`
    : `${count.format(metadata.count)} vietas Latvijā`;
}

export function installTransitLayers(map: Map) {
  const kind = "publicTransport";
  const color: ExpressionSpecification = [
    "match",
    ["get", "routeType"],
    TRANSIT_MODES[0].type,
    TRANSIT_MODES[0].color,
    ...TRANSIT_MODES.slice(1).flatMap((mode) => [mode.type, mode.color]),
    "#677d83",
  ];
  const before = firstLabelLayerId(map);
  map.addLayer(
    {
      id: kind,
      type: "line",
      source: kind,
      filter: ["==", ["geometry-type"], "LineString"],
      layout: { visibility: "none", "line-cap": "round", "line-join": "round" },
      paint: {
        "line-color": color,
        "line-opacity": 0.78,
        "line-width": [
          "interpolate",
          ["linear"],
          ["zoom"],
          5,
          0.8,
          12,
          2.2,
          17,
          4,
        ],
      },
    },
    before,
  );
  map.addLayer({
    id: `${kind}-stops`,
    type: "circle",
    maxzoom: 12,
    source: kind,
    filter: ["==", ["geometry-type"], "Point"],
    layout: { visibility: "none" },
    paint: {
      "circle-color": "#fff",
      "circle-stroke-color": "#326fa8",
      "circle-stroke-width": 1.3,
      "circle-radius": [
        "interpolate",
        ["linear"],
        ["zoom"],
        5,
        0.4,
        10,
        1.4,
        13,
        3,
        17,
        4.5,
      ],
    },
  });
  map.addLayer({
    id: `${kind}-labels`,
    type: "symbol",
    source: kind,
    minzoom: 13,
    filter: ["==", ["geometry-type"], "LineString"],
    layout: {
      visibility: "none",
      "symbol-placement": "line",
      "symbol-spacing": 250,
      "text-field": ["get", "routeNumber"],
      "text-font": ["Noto Sans Regular"],
      "text-size": 11,
      "text-allow-overlap": false,
      "text-padding": 8,
    },
    paint: {
      "text-color": color,
      "text-halo-color": "#fff",
      "text-halo-width": 2,
    },
  });
}

/** MapLibre serializes nested properties, so keep the payload flat and explicit. */
export function mobilityInspection(
  p: Record<string, unknown>,
): OverlayInspection {
  const facts: { label: string; value: string }[] = [];
  const add = (label: string, key: string) => {
    if (typeof p[key] === "string" && p[key])
      facts.push({ label, value: p[key] });
  };
  add("Maršruts", "routeName");
  add("Maršruti", "routes");
  add("Platforma", "platform");
  add("Adrese", "address");
  if (p.operator !== p.title) add("Operators", "operator");
  if (p.brand !== p.title && p.brand !== p.operator) add("Tīkls", "brand");
  add("Savienojumi", "connectors");
  add("Uzlādes vietas", "capacity");
  add("Degviela", "fuels");
  add("Darba laiks", "openingHours");
  add("Piekļuve", "access");
  add("Maksa avotā", "fee");
  let url: string | undefined;
  try {
    const candidate = new URL(String(p.url));
    if (
      candidate.protocol === "https:" &&
      ["www.openstreetmap.org", "saraksti.lv"].includes(candidate.hostname)
    )
      url = candidate.href;
  } catch {
    /* Missing source links remain absent. */
  }
  return {
    items: [
      {
        id: String(p.id),
        title: String(p.title),
        facts,
        url,
        detail: stopDetail(p),
      },
    ],
    limited: false,
  };
}

const DEPARTURE_FEEDS = ["publicTransport", "regionalBuses", "trains"];
/** Stops of the timetable feeds load their next departures in the popup. */
export function stopDetail(p: Record<string, unknown>): ItemDetail | undefined {
  const id = String(p.id ?? "");
  return p.featureType === "stop" &&
    DEPARTURE_FEEDS.includes(String(p.kind)) &&
    id.startsWith("stop:")
    ? { type: "departures", feed: String(p.kind), stopId: id.slice(5) }
    : undefined;
}
