import type { ExpressionSpecification, Map } from "maplibre-gl";
import type { OverlayInspection } from "./map-overlays";
import { number } from "./format.ts";

/**
 * LVĢMC hourly station observations (CC0) and the air-quality stations of the
 * monthly publication. The snapshot and per-station series are prepared by
 * atlas.map_meteo; the page only draws the latest values and a 24 h popup chart.
 */
export const METEO_LAYERS = {
  meteo: {
    type: "geojson" as const,
    dataScope: "national" as const,
    label: "Laiks un gaisa kvalitāte",
    group: "Laiks",
    minzoom: 0,
    dataUrl: "/api/v1/map/meteo/stations.geojson",
    color: "#2f7f9a",
    sourceUrl:
      "https://data.gov.lv/dati/lv/dataset/hidrometeorologiskie-noverojumi",
    attribution: "LVĢMC · CC0",
    description:
      "LVĢMC meteoroloģisko staciju pēdējie stundas novērojumi: temperatūra, nokrišņi, vējš, mitrums un spiediens; klikšķis rāda pēdējo 24 stundu gaitu. Stundas vērtības ir par iepriekšējo stundu, dati iepriekš tikai pamata kontrolēti. Gaisa kvalitātes stacijas (violeti apļi) rāda jaunāko mēneša publikācijā iekļauto stundas vērtību, nevis tiešraides mērījumu. Dati atjaunojas pēc pieprasījuma ne biežāk kā reizi stundā.",
  },
};
export type MeteoKind = keyof typeof METEO_LAYERS;
export const isMeteoLayer = (kind: string): kind is MeteoKind =>
  Object.hasOwn(METEO_LAYERS, kind);

export type MeteoMetadata = {
  count: number;
  meteoStations?: number;
  airStations?: number;
  source: {
    publisher: string;
    url: string;
    airUrl?: string;
    licence: string;
    fetchedAt: string;
    observedAt?: string;
    airObservedAt?: string | null;
  };
};

/** Temperature ramp (°C) shared by the map markers and the legend. */
export const TEMPERATURE_STOPS: [number, string][] = [
  [-20, "#3b5ba9"],
  [-5, "#5a9bd0"],
  [0, "#8ccbe0"],
  [5, "#9bd0a6"],
  [10, "#d5dd7e"],
  [15, "#f2c063"],
  [20, "#ee8f4a"],
  [28, "#d0503f"],
];
const NO_TEMPERATURE = "#9aa5a8";
const AIR_COLOR = "#7b5ea7";
const isAir: ExpressionSpecification = ["==", ["get", "stationType"], "air"];

export function installMeteoLayers(map: Map, kind: string) {
  const ramp: ExpressionSpecification = [
    "case",
    isAir,
    AIR_COLOR,
    ["has", "temperature"],
    [
      "interpolate",
      ["linear"],
      ["get", "temperature"],
      ...TEMPERATURE_STOPS.flat(),
    ] as unknown as ExpressionSpecification,
    NO_TEMPERATURE,
  ];
  map.addLayer({
    id: kind,
    type: "circle",
    source: kind,
    layout: { visibility: "none" },
    paint: {
      "circle-color": ramp,
      "circle-stroke-color": "#ffffff",
      "circle-stroke-width": 1.5,
      "circle-radius": [
        "interpolate",
        ["linear"],
        ["zoom"],
        4,
        6,
        8,
        11,
        12,
        13,
      ],
    },
  });
  map.addLayer({
    id: `${kind}-labels`,
    type: "symbol",
    source: kind,
    minzoom: 6,
    filter: ["has", "temperature"],
    layout: {
      visibility: "none",
      "text-field": [
        "concat",
        ["to-string", ["round", ["get", "temperature"]]],
        "°",
      ],
      "text-font": ["Noto Sans Regular"],
      "text-size": 11,
      "text-allow-overlap": true,
      "text-ignore-placement": true,
    },
    paint: {
      "text-color": [
        "case",
        [
          "any",
          ["<", ["get", "temperature"], -5],
          [">=", ["get", "temperature"], 25],
        ],
        "#ffffff",
        "#1f2a2e",
      ],
    },
  });
  map.addLayer({
    id: `${kind}-air-labels`,
    type: "symbol",
    source: kind,
    minzoom: 6,
    filter: isAir,
    layout: {
      visibility: "none",
      "text-field": "GK",
      "text-font": ["Noto Sans Regular"],
      "text-size": 9,
      "text-allow-overlap": true,
      "text-ignore-placement": true,
    },
    paint: { "text-color": "#ffffff" },
  });
}

/** Ids drawn for the layer; labels share its visibility. */
export const meteoLayerIds = (kind: string) => [
  kind,
  `${kind}-labels`,
  `${kind}-air-labels`,
];

const COMPASS = ["Z", "ZA", "A", "DA", "D", "DR", "R", "ZR"];
/** Wind direction in degrees (where the wind blows from) as a Latvian compass point. */
export function compass(degrees: number) {
  return COMPASS[Math.round((((degrees % 360) + 360) % 360) / 45) % 8];
}

const zone = "Europe/Riga";
const timeFormat = new Intl.DateTimeFormat("lv-LV", {
  timeZone: zone,
  day: "2-digit",
  month: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});
/** "09.10. 23:00" in Latvian time for a UTC `…Z` stamp; source stamps without Z stay as given. */
export function localTime(stamp: string) {
  if (!stamp.endsWith("Z")) {
    const [day, time] = stamp.split("T");
    return `${day.slice(8, 10)}.${day.slice(5, 7)}. ${time.slice(0, 5)}`;
  }
  return timeFormat.format(new Date(stamp)).replace(", ", " ");
}

const DEGREE = (v: number) => `${number(v, 1)} °C`;
const FACTS: {
  key: string;
  label: string;
  format: (value: number, p: Record<string, unknown>) => string;
}[] = [
  { key: "temperature", label: "Temperatūra", format: DEGREE },
  {
    key: "precipitation",
    label: "Nokrišņi stundā",
    format: (v) => `${number(v, 1)} mm`,
  },
  {
    key: "wind",
    label: "Vējš",
    format: (v, p) =>
      `${number(v, 1)} m/s${typeof p.windDirection === "number" ? ` · ${compass(p.windDirection)}` : ""}${typeof p.windGust === "number" ? ` · brāzmas ${number(p.windGust, 1)}` : ""}`,
  },
  { key: "humidity", label: "Gaisa mitrums", format: (v) => `${number(v)} %` },
  { key: "pressure", label: "Spiediens", format: (v) => `${number(v)} hPa` },
  { key: "pm25", label: "PM2,5", format: (v) => `${number(v)} µg/m³` },
  { key: "pm10", label: "PM10", format: (v) => `${number(v)} µg/m³` },
  { key: "no2", label: "NO₂", format: (v) => `${number(v)} µg/m³` },
  { key: "o3", label: "O₃", format: (v) => `${number(v)} µg/m³` },
];

/** Popup record: latest values with their hour; the 24 h charts load beside it. */
export function meteoInspection(p: Record<string, unknown>): OverlayInspection {
  const facts: { label: string; value: string }[] = [];
  const air = p.stationType === "air";
  for (const { key, label, format } of FACTS)
    if (typeof p[key] === "number")
      facts.push({ label, value: format(p[key], p) });
  if (typeof p.observedAt === "string")
    facts.push({
      label: air ? "Jaunākais publicētais mērījums" : "Novērojumi līdz",
      value: `${localTime(p.observedAt)}${air ? " (laiks kā avotā)" : ""}`,
    });
  return {
    items: [
      {
        id: String(p.id),
        title: String(p.title),
        facts,
        detail: { type: "meteo", stationId: String(p.id) },
      },
    ],
    limited: false,
  };
}

export type MeteoSeries = {
  title: string;
  stationType: "meteo" | "air";
  observedAt: string;
  series: Record<string, [string, number][]>;
  parameters: Record<string, { label: string; unit: string }>;
  air: Record<string, { label: string; unit: string }>;
};

/** Source stamp ("…Z", or local without zone for the monthly air files) as a time. */
export const stampMs = (stamp: string) =>
  new Date(stamp.endsWith("Z") ? stamp : `${stamp}Z`).getTime();

export function isStale(observedAt: string, now = Date.now()) {
  return now - stampMs(observedAt) > 6 * 3600 * 1000;
}
