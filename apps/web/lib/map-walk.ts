import type {
  ExpressionSpecification,
  GeoJSONSource,
  LayerSpecification,
  Map as MapLibreMap,
} from "maplibre-gl";

export type Position = [number, number];
export type TravelMode = "foot" | "car";
export type WalkPlace = {
  id: string;
  category: string;
  title: string;
  minutes: number;
  coordinates: Position;
  route: Position[];
  url: string;
  connectorMeters: number;
};
export type WalkResult = {
  origin: Position;
  snapped: Position;
  connectorMeters: number;
  minutes: number;
  speedKmh: number;
  items: WalkPlace[];
  counts: Record<string, number>;
  limited: boolean;
  source: { updatedAt: string; licence: string; url: string };
  network: GeoJSON.Feature;
};
/** What is reachable from where, how long and by which means. */
export type WalkQuery = { origin: Position; minutes: number; mode: TravelMode };

export const WALK_CATEGORIES: Record<string, { label: string; color: string }> =
  {
    grocery: { label: "Pārtika", color: "#db9440" },
    pharmacy: { label: "Aptiekas", color: "#3d9c8d" },
    education: { label: "Izglītība", color: "#7973b9" },
    park: { label: "Parki un rotaļas", color: "#569650" },
    cafe: { label: "Kafejnīcas", color: "#b97456" },
    transport: { label: "Pieturas", color: "#397fad" },
  };

const DEFAULT_MINUTES = 15;

/** The walk view stored in the page URL; an origin outside Latvia is ignored. */
export function readWalkUrl(search: string) {
  const params = new URLSearchParams(search);
  const point = params.get("walk")?.split(",").map(Number);
  const inLatvia =
    point?.length === 2 &&
    point.every(Number.isFinite) &&
    point[0] >= 20.8 &&
    point[0] <= 28.3 &&
    point[1] >= 55.6 &&
    point[1] <= 58.2;
  const minutes = Number(params.get("minutes") || DEFAULT_MINUTES);
  return {
    origin: inLatvia ? (point as Position) : null,
    minutes: Number.isFinite(minutes)
      ? Math.max(5, Math.min(30, Math.round(minutes)))
      : DEFAULT_MINUTES,
    mode: (params.get("travel") === "car" ? "car" : "foot") as TravelMode,
  };
}

const originText = (origin: Position) =>
  origin.map((value) => value.toFixed(5)).join(",");

export function writeWalkUrl(
  open: boolean,
  origin: Position | null,
  minutes: number,
  mode: TravelMode,
) {
  const url = new URL(window.location.href);
  if (open && origin) url.searchParams.set("walk", originText(origin));
  else url.searchParams.delete("walk");
  if (open) {
    url.searchParams.set("minutes", String(minutes));
    url.searchParams.set("travel", mode);
  } else {
    url.searchParams.delete("minutes");
    url.searchParams.delete("travel");
  }
  window.history.replaceState(null, "", url.pathname + url.search);
}

const MAX_CACHED_RESULTS = 32;
const cachedResults = new Map<string, WalkResult>();
const queryKey = ({ origin, minutes, mode }: WalkQuery) =>
  `${originText(origin)}:${minutes}:${mode}`;

export const cachedWalk = (query: WalkQuery) =>
  cachedResults.get(queryKey(query));

export async function fetchWalk(
  query: WalkQuery,
  signal: AbortSignal,
): Promise<WalkResult> {
  const { origin, minutes, mode } = query;
  const response = await fetch(
    `/api/v1/map/walk?lng=${origin[0]}&lat=${origin[1]}&minutes=${minutes}&mode=${mode}`,
    { signal },
  );
  const body = await response.json();
  if (!response.ok)
    throw new Error(
      typeof body.detail === "string" ? body.detail : "Aprēķins neizdevās.",
    );
  if (!Array.isArray(body.items) || !body.network)
    throw new Error("Aprēķins neizdevās.");
  if (cachedResults.size >= MAX_CACHED_RESULTS)
    cachedResults.delete(cachedResults.keys().next().value!);
  cachedResults.set(queryKey(query), body);
  return body;
}

const EMPTY: GeoJSON.FeatureCollection = {
  type: "FeatureCollection",
  features: [],
};
const collection = (
  features: GeoJSON.Feature[],
): GeoJSON.FeatureCollection => ({ type: "FeatureCollection", features });

export const WALK_PLACES_LAYER = "walk-places";
/** Sources and layers share their ids. */
const WALK_LAYER_IDS = [
  "walk-network",
  WALK_PLACES_LAYER,
  "walk-route",
  "walk-origin",
];
const WALK_LAYERS: LayerSpecification[] = [
  {
    id: "walk-network",
    type: "line",
    source: "walk-network",
    layout: {
      visibility: "none",
      "line-cap": "round",
      "line-join": "round",
    },
    paint: {
      "line-color": "#56a38d",
      "line-width": ["interpolate", ["linear"], ["zoom"], 10, 1, 14, 2, 17, 4],
      "line-opacity": 0.6,
    },
  },
  {
    id: "walk-route",
    type: "line",
    source: "walk-route",
    layout: {
      visibility: "none",
      "line-cap": "round",
      "line-join": "round",
    },
    paint: { "line-color": "#006dd4", "line-width": 5 },
  },
  {
    id: WALK_PLACES_LAYER,
    type: "circle",
    source: WALK_PLACES_LAYER,
    layout: { visibility: "none" },
    paint: {
      "circle-radius": 5,
      "circle-color": [
        "match",
        ["get", "category"],
        ...Object.entries(WALK_CATEGORIES).flatMap(([category, { color }]) => [
          category,
          color,
        ]),
        "#777",
      ] as unknown as ExpressionSpecification,
      "circle-stroke-color": "#fff",
      "circle-stroke-width": 1.5,
    },
  },
  {
    id: "walk-origin",
    type: "circle",
    source: "walk-origin",
    layout: { visibility: "none" },
    paint: {
      "circle-radius": 7,
      "circle-color": "#006dd4",
      "circle-stroke-color": "#fff",
      "circle-stroke-width": 3,
    },
  },
];

export function installWalkLayers(map: MapLibreMap) {
  for (const id of WALK_LAYER_IDS)
    if (!map.getSource(id))
      map.addSource(id, {
        type: "geojson",
        data: EMPTY,
        attribution:
          '<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors · ODbL</a>',
      });
  if (!map.getLayer("walk-network"))
    for (const layer of WALK_LAYERS) map.addLayer(layer);
}

export function showWalkLayers(map: MapLibreMap, visible: boolean) {
  if (!map.getLayer("walk-network")) return;
  for (const id of WALK_LAYER_IDS)
    map.setLayoutProperty(id, "visibility", visible ? "visible" : "none");
}

function setWalkData(
  map: MapLibreMap,
  id: string,
  data: GeoJSON.FeatureCollection,
) {
  map.getSource<GeoJSONSource>(id)?.setData(data);
}

export function drawWalkNetwork(
  map: MapLibreMap,
  network: GeoJSON.Feature | undefined,
  origin: Position | null,
) {
  setWalkData(map, "walk-network", network ? collection([network]) : EMPTY);
  setWalkData(
    map,
    "walk-origin",
    origin
      ? collection([
          {
            type: "Feature",
            properties: {},
            geometry: { type: "Point", coordinates: origin },
          },
        ])
      : EMPTY,
  );
}

export function drawWalkPlaces(map: MapLibreMap, places: WalkPlace[]) {
  setWalkData(
    map,
    WALK_PLACES_LAYER,
    collection(
      places.map((place) => ({
        type: "Feature",
        properties: { id: place.id, category: place.category },
        geometry: { type: "Point", coordinates: place.coordinates },
      })),
    ),
  );
}

export function drawWalkRoute(map: MapLibreMap, place: WalkPlace | null) {
  setWalkData(
    map,
    "walk-route",
    place
      ? collection([
          {
            type: "Feature",
            properties: {},
            geometry: { type: "LineString", coordinates: place.route },
          },
        ])
      : EMPTY,
  );
}

/** Fit the route; on a phone it stays below the panel covering the top. */
export function fitWalkRoute(
  map: MapLibreMap,
  route: Position[],
  mobile: boolean,
) {
  const lngs = route.map(([lng]) => lng);
  const lats = route.map(([, lat]) => lat);
  map.fitBounds(
    [
      [Math.min(...lngs), Math.min(...lats)],
      [Math.max(...lngs), Math.max(...lats)],
    ],
    {
      padding: mobile
        ? {
            top: Math.min(320, map.getContainer().clientHeight / 2),
            bottom: 48,
            left: 24,
            right: 24,
          }
        : 60,
      maxZoom: 16,
      duration: 400,
    },
  );
}
