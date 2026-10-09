/**
 * GEO RĪGA 3D open data on the map: LOD2/LOD1 building models and the terrain
 * model (DTM), all prepared once by `python -m atlas.import_georiga_3d`.
 */
import { number } from "./format.ts";

/** Which 3D buildings the map draws when 3D is on. */
export type BuildingModel = "auto" | "lod2" | "lod1";
export const BUILDING_MODELS: BuildingModel[] = ["auto", "lod2", "lod1"];
export type Buildings3dStatus =
  "off" | "zoom" | "outside" | "loading" | "ready" | "error" | "missing";
type Bounds = [number, number, number, number];

export const GEORIGA_ATTRIBUTION =
  '<a href="https://georiga.eu/atvertie-dati/" target="_blank" rel="noopener">© GEO RĪGA</a> · <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a>';
export const GEORIGA_PAGES = {
  lod1: "https://georiga.eu/atvertie-dati/lod1/",
  lod2: "https://georiga.eu/atvertie-dati/lod2/",
  dtm: "https://georiga.eu/atvertie-dati/digitalais-reljefa-modelis-dtm/",
} as const;
/** The overview blocks of the LOD2 tileset are selected from about here. */
export const LOD2_MIN_ZOOM = 13.5;
export const LOD1_MIN_ZOOM = 14;
export const RELIEF_KIND = "reliefRiga";
/** Envelope of GEO RĪGA's 24 published DTM sheets (TKS-93 1:5000). */
export const RELIEF_BOUNDS: Bounds = [23.9995, 56.911, 24.2065, 57.091];

export function parseBuildingModel(value: string | null): BuildingModel {
  return value === "lod2" || value === "lod1" ? value : "auto";
}

export type ManifestPart = {
  available: boolean;
  generation?: string;
  bounds?: Bounds;
  coverage?: Bounds[];
  sourceUrl?: string;
  sourceModified?: string | null;
  prepared?: string | null;
};
export type Georiga3dManifest = {
  attribution: string;
  lod2: ManifestPart & {
    tileset?: string;
    buildings?: number;
    areas?: number;
    completeCity?: boolean;
  };
  lod1: ManifestPart & {
    tiles?: string[];
    sourceLayer?: string;
    minzoom?: number;
    maxzoom?: number;
    buildings?: number;
  };
  dtm: ManifestPart & {
    elevation?: [number, number];
    sheets?: number;
    hillshade?: { tiles: string[]; minzoom: number; maxzoom: number };
    contours?: { tiles: string[]; minzoom: number; maxzoom: number };
  };
};

const UNAVAILABLE: Georiga3dManifest = {
  attribution: "© GEO RĪGA · CC BY 4.0",
  lod2: { available: false },
  lod1: { available: false },
  dtm: { available: false },
};

let manifest: Promise<Georiga3dManifest> | undefined;

/** One shared request; a failure is retried on the next call. */
export function loadGeoriga3d(): Promise<Georiga3dManifest> {
  manifest ??= fetch("/api/v1/map/georiga-3d/manifest", { cache: "no-store" })
    .then(async (response) => {
      if (!response.ok) throw new Error("GEO RĪGA 3D manifest unavailable");
      return normalizeManifest(await response.json());
    })
    .catch((error) => {
      manifest = undefined;
      throw error;
    });
  return manifest;
}

const isBounds = (value: unknown): value is Bounds =>
  Array.isArray(value) &&
  value.length === 4 &&
  value.every((v) => typeof v === "number" && Number.isFinite(v)) &&
  value[0] < value[2] &&
  value[1] < value[3];

/** Only well-formed local URLs and boxes are used; anything else is "missing". */
export function normalizeManifest(raw: unknown): Georiga3dManifest {
  if (!raw || typeof raw !== "object") return UNAVAILABLE;
  const data = raw as Record<string, Record<string, unknown> | undefined>;
  const part = (key: "lod2" | "lod1" | "dtm") => {
    const value = data[key];
    if (!value || value.available !== true || !isBounds(value.bounds))
      return { available: false };
    return {
      ...value,
      coverage: Array.isArray(value.coverage)
        ? value.coverage.filter(isBounds)
        : [],
    } as ManifestPart;
  };
  const local = (url: unknown) =>
    typeof url === "string" && url.startsWith("/api/v1/map/georiga-3d/");
  const lod2 = part("lod2") as Georiga3dManifest["lod2"];
  if (lod2.available && !local(lod2.tileset)) lod2.available = false;
  const lod1 = part("lod1") as Georiga3dManifest["lod1"];
  if (
    lod1.available &&
    !(Array.isArray(lod1.tiles) && lod1.tiles.length && lod1.tiles.every(local))
  )
    lod1.available = false;
  const dtm = part("dtm") as Georiga3dManifest["dtm"];
  return {
    attribution:
      typeof data.attribution === "string"
        ? (data.attribution as unknown as string)
        : UNAVAILABLE.attribution,
    lod2,
    lod1,
    dtm,
  };
}

export function intersectsAny(view: number[], boxes: Bounds[] | undefined) {
  const [w, s, e, n] = view;
  return (boxes ?? []).some(
    (b) => b[0] <= e && b[2] >= w && b[1] <= n && b[3] >= s,
  );
}

/** Status of a building model for the current view. */
export function buildingsStatus(
  part: ManifestPart | undefined,
  view: number[],
  zoom: number,
  minZoom: number,
): Buildings3dStatus {
  if (!part) return "loading";
  if (!part.available) return "missing";
  if (zoom < minZoom) return "zoom";
  return intersectsAny(
    view,
    part.coverage?.length ? part.coverage : part.bounds ? [part.bounds] : [],
  )
    ? "ready"
    : "outside";
}

export type Lod2Building = {
  id: string;
  area: string;
  objectId: number | null;
  height: number;
  roofMean: number;
  top: number;
  base: number;
  footprintArea: number;
  source: {
    label: string;
    url: string;
    file?: string;
    modified?: string | null;
  };
};
export type Fact = { label: string; value: string };

const metres = (value: unknown) =>
  typeof value === "number" && Number.isFinite(value)
    ? `${number(value, 1)} m`
    : null;
const squareMetres = (value: unknown) =>
  typeof value === "number" && Number.isFinite(value) && value > 0
    ? `${number(value)} m²`
    : null;
const facts = (rows: [string, string | null][]): Fact[] =>
  rows.flatMap(([label, value]) => (value ? [{ label, value }] : []));

/** Popup rows for a picked LOD2 building; values computed from the model. */
export function lod2Facts(building: Lod2Building): Fact[] {
  return facts([
    ["Apkaime", building.area || null],
    ["Augstums", metres(building.height)],
    ["Jumta vidējais augstums", metres(building.roofMean)],
    ["Augstākā punkta atzīme", metres(building.top)],
    ["Pamatnes atzīme", metres(building.base)],
    ["Pamatnes laukums", squareMetres(building.footprintArea)],
    [
      "Objekta ID",
      building.objectId != null
        ? `${building.area} · ${building.objectId}`
        : null,
    ],
  ]);
}

/** Popup rows for a clicked LOD1 block (attributes as published). */
export function lod1Facts(properties: Record<string, unknown>): Fact[] {
  return facts([
    ["Augstums", metres(properties.height)],
    ["Pamatnes atzīme", metres(properties.base)],
    ["Pamatnes laukums", squareMetres(properties.area)],
    [
      "Objekta ID",
      typeof properties.objectid === "number"
        ? String(properties.objectid)
        : null,
    ],
  ]);
}

export function elevationFact(elevation: unknown): Fact[] {
  const value = metres(elevation);
  return value
    ? [{ label: "Zemes virsmas augstums", value: `${value} (LAS-2000.5)` }]
    : [];
}

/** Catalogue entry: the hillshade is an ordinary raster overlay of the map. */
export const RELIEF_LAYERS = {
  [RELIEF_KIND]: {
    label: "Reljefs un horizontāles · Rīga",
    group: "Reljefs",
    description:
      "GEO RĪGA digitālais reljefa modelis (DTM): zemes virsma bez ēkām un koku, 2022. gada augusta aerolāzerskenēšana, 10 cm izšķirtspēja, augstumi LAS-2000.5. Pieejams Rīgas vēsturiskajam centram, tā aizsardzības zonai un 13 apbūves aizsardzības teritorijām. Kartē sagatavots 1 m režģī: ēnojums ar pastiprinātu reljefu un horizontāles ik 1 m (ik 5 m tālākā mērogā). Klikšķis rāda zemes augstumu.",
    minzoom: 12,
    maxzoom: 16,
    bounds: RELIEF_BOUNDS,
    sourceUrl: GEORIGA_PAGES.dtm,
    attribution: GEORIGA_ATTRIBUTION,
    tileUrl: "/api/v1/map/georiga-3d/dtm/hillshade/{z}/{x}/{y}.webp",
    inspectable: true,
  },
};
export const RELIEF_CONTOUR_TILES =
  "/api/v1/map/georiga-3d/dtm/contours/{z}/{x}/{y}.mvt";
export const RELIEF_CONTOUR_LAYERS = [
  "relief-contours",
  "relief-contour-labels",
];

/** Contour lines and their height labels; hillshade is a catalogue raster. */
export function contourLayerSpecs(source: string) {
  const major = ["==", ["get", "major"], true];
  const label = ["concat", ["to-string", ["get", "ele"]], " m"];
  return [
    {
      id: "relief-contours",
      type: "line",
      source,
      "source-layer": "contours",
      minzoom: 13,
      layout: { visibility: "none", "line-join": "round" },
      filter: ["any", major, [">=", ["zoom"], 14]],
      paint: {
        "line-color": "#8a6a4a",
        "line-opacity": ["case", major, 0.75, 0.45],
        "line-width": [
          "interpolate",
          ["linear"],
          ["zoom"],
          13,
          ["case", major, 0.8, 0.4],
          17,
          ["case", major, 1.5, 0.8],
        ],
      },
    },
    {
      id: "relief-contour-labels",
      type: "symbol",
      source,
      "source-layer": "contours",
      minzoom: 14,
      layout: {
        visibility: "none",
        "symbol-placement": "line",
        "symbol-spacing": 320,
        "text-field": label,
        "text-font": ["Noto Sans Regular"],
        "text-size": ["interpolate", ["linear"], ["zoom"], 14, 10, 18, 12],
        "text-max-angle": 30,
        "text-padding": 4,
      },
      filter: ["any", major, [">=", ["zoom"], 16]],
      paint: {
        "text-color": "#6d5136",
        "text-halo-color": "rgba(255,255,255,0.9)",
        "text-halo-width": 1.4,
      },
    },
  ];
}

/** Paint for the GEO RĪGA LOD1 blocks drawn by MapLibre. */
export const LOD1_PAINT = {
  "fill-extrusion-color": "#d7d2c8",
  "fill-extrusion-height": ["coalesce", ["get", "height"], 0],
  "fill-extrusion-base": 0,
  "fill-extrusion-opacity": 0.92,
  "fill-extrusion-vertical-gradient": true,
};
