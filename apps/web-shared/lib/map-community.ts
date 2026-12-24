import type { Map, ExpressionSpecification } from "maplibre-gl";
import type { OverlayInspection } from "./map-overlays";
import { installMapMarkerLayer } from "./map-marker-icons";
import { firstLabelLayerId } from "./map-basemap";
import { stopDetail } from "./map-mobility";

const snapshot = (
  kind: string,
  label: string,
  group: string,
  color: string,
  sourceUrl: string,
  attribution: string,
  description: string,
) => ({
  type: "geojson" as const,
  dataScope: "national" as const,
  minzoom: 0,
  dataUrl: `/api/v1/map/community/${kind}.geojson`,
  label,
  group,
  color,
  sourceUrl,
  attribution,
  description,
});
export const COMMUNITY_LAYERS = {
  buildingEnergy: snapshot(
    "buildingEnergy",
    "Ēku energoefektivitāte",
    "Mājokļa izmaksas",
    "#319866",
    "https://data.gov.lv/dati/lv/dataset/bis_ygdi8jmgg-bneuijz7wiwq",
    "BIS · CC0 / VZD · CC BY 4.0",
    "BIS spēkā esošie visas ēkas energosertifikāti, piesaistīti VZD ēku kontūrām pēc kadastra apzīmējuma. Ēkas daļu un pagaidu sertifikāti nav attiecināti uz visu ēku. Nekrāsota ēka nenozīmē sliktu energoefektivitāti.",
  ),
  cycling: snapshot(
    "cycling",
    "Veloinfrastruktūra",
    "Transports",
    "#269467",
    "https://data.gov.lv/dati/lv/dataset/veloinfrastruktura",
    "GEO RĪGA · CC BY 4.0",
    "Rīgas pašvaldības publicētā veloinfrastruktūra. Esošie un plānotie posmi attēloti atsevišķi; plānota infrastruktūra vēl var nebūt izbūvēta.",
  ),
  populationDensity: snapshot(
    "populationDensity",
    "Iedzīvotāju blīvums",
    "Apkārtne",
    "#8858a6",
    "https://stat.gov.lv/en/statistics-themes/population/population/maps/k132-population-experimental-statistics",
    "CSP · CC BY 4.0",
    "CSP eksperimentālā statistika: iedzīvotāju skaits oficiālajās 1 km² režģa šūnās. Mazās vērtības avotā aizsargātas un norādītas kā intervāls 1–10. Tie ir iedzīvotāji, nevis dienas apmeklētāju plūsma; tukša šūna nav automātiski nulle.",
  ),
  regionalBuses: snapshot(
    "regionalBuses",
    "Reģionālie autobusi",
    "Transports",
    "#b87c29",
    "https://data.gov.lv/dati/lv/dataset/atd-gtfs",
    "Autotransporta direkcija · CC0",
    "ATD reģionālo autobusu publicētās pieturas un maršrutu ģeometrija, ja tā pieejama GTFS avotā. Reisu varianti redzami kopā. Šī nav transporta atrašanās vietu vai ierašanās laiku tiešraide.",
  ),
  trains: snapshot(
    "trains",
    "Vilcieni",
    "Transports",
    "#7856ab",
    "https://data.gov.lv/dati/lv/dataset/iekszemes-dzelzcela-vilcienu-kustibas-saraksts-gtfs-formata",
    "Autotransporta direkcija (Vivi) · CC0",
    "Vivi GTFS vilcienu maršruti un stacijas. Attēlotas avota līnijas un reisu varianti; konkrētās dienas reisu pārbaudi sarakstā. Nav kavējumu vai transportlīdzekļu tiešraides.",
  ),
  shelters: snapshot(
    "shelters",
    "Patvertnes",
    "Drošība",
    "#327cb6",
    "https://data.gov.lv/dati/lv/dataset/rigas-valstspilsetas-pasvaldibas-teritorija-izvietotas-publiskas-patvertnes",
    "GEO RĪGA · CC BY 4.0",
    "Rīgas pašvaldības publicētās patvertņu ieejas un ēkas. Ietilpība ir avotā norādītais plānotais cilvēku skaits. Pieejamību un norādes ārkārtas situācijā pārbaudi 112.lv; ārpus Rīgas šajā avotā datu nav.",
  ),
};
export type CommunityKind = keyof typeof COMMUNITY_LAYERS;
export function isCommunityLayer(kind: string): kind is CommunityKind {
  return Object.hasOwn(COMMUNITY_LAYERS, kind);
}
export type CommunityMetadata = {
  count: number;
  bounds?: [number, number, number, number];
  routes?: number;
  routeGeometries?: number;
  stops?: number;
  year?: number;
  entrances?: number;
  buildings?: number;
  serviceFrom?: string;
  serviceUntil?: string;
  geometrySource?: { publisher: string; licence: string; url: string };
  source: {
    publisher?: string;
    fetchedAt?: string;
    publishedAt?: string;
    updatedAt?: string;
    licence?: string;
    url?: string;
    mirror?: string;
    mirrorUrl?: string;
    archiveDownloadedAt?: string;
  };
  [key: string]: unknown;
};
export const ENERGY_COLORS = {
  "A+": "#19764e",
  A: "#319866",
  B: "#74ac53",
  C: "#b2b84b",
  D: "#d6ac3c",
  E: "#d6873a",
  F: "#c35d40",
};
export const POPULATION_COLORS = [
  "#e6ddef",
  "#c1a7d3",
  "#9576b5",
  "#764c9c",
  "#573478",
];

export function communityLayerIds(kind: string) {
  return [
    kind,
    `${kind}-planned`,
    `${kind}-unknown`,
    `${kind}-outline`,
    `${kind}-stops`,
    `${kind}-stop-icons`,
  ];
}
export function installCommunityLayers(map: Map, kind: CommunityKind) {
  const before = firstLabelLayerId(map);
  const polygon: ExpressionSpecification = ["==", ["geometry-type"], "Polygon"];
  const line: ExpressionSpecification = ["==", ["geometry-type"], "LineString"];
  const color = COMMUNITY_LAYERS[kind].color;
  if (kind === "cycling") {
    map.addLayer(
      {
        id: kind,
        type: "line",
        source: kind,
        filter: ["all", line, ["==", ["get", "status"], "existing"]],
        layout: {
          visibility: "none",
          "line-cap": "round",
          "line-join": "round",
        },
        paint: {
          "line-color": color,
          "line-width": [
            "interpolate",
            ["linear"],
            ["zoom"],
            5,
            1,
            13,
            3,
            18,
            5,
          ],
        },
      },
      before,
    );
    map.addLayer(
      {
        id: `${kind}-planned`,
        type: "line",
        source: kind,
        filter: ["all", line, ["==", ["get", "status"], "planned"]],
        layout: { visibility: "none" },
        paint: {
          "line-color": "#978652",
          "line-width": 2.5,
          "line-dasharray": [2, 2],
        },
      },
      before,
    );
    map.addLayer(
      {
        id: `${kind}-unknown`,
        type: "line",
        source: kind,
        filter: ["all", line, ["==", ["get", "status"], "unknown"]],
        layout: { visibility: "none" },
        paint: {
          "line-color": "#8e9089",
          "line-width": 2,
          "line-dasharray": [1, 2],
        },
      },
      before,
    );
  } else if (kind === "regionalBuses" || kind === "trains") {
    map.addLayer(
      {
        id: kind,
        type: "line",
        source: kind,
        filter: line,
        layout: {
          visibility: "none",
          "line-cap": "round",
          "line-join": "round",
        },
        paint: {
          "line-color": color,
          "line-opacity": 0.7,
          "line-width": [
            "interpolate",
            ["linear"],
            ["zoom"],
            5,
            0.7,
            12,
            2,
            17,
            4,
          ],
        },
      },
      before,
    );
    installMapMarkerLayer(map, kind, { id: `${kind}-stop-icons` });
  } else {
    const fill: ExpressionSpecification | string =
      kind === "buildingEnergy"
        ? ([
            "match",
            ["get", "energyClass"],
            ...Object.entries(ENERGY_COLORS).flatMap(([key, value]) => [
              key,
              value,
            ]),
            "#aaa",
          ] as unknown as ExpressionSpecification)
        : kind === "populationDensity"
          ? [
              "step",
              ["coalesce", ["get", "densityHigh"], 0],
              POPULATION_COLORS[0],
              11,
              POPULATION_COLORS[1],
              101,
              POPULATION_COLORS[2],
              1001,
              POPULATION_COLORS[3],
              5001,
              POPULATION_COLORS[4],
            ]
          : color;
    map.addLayer(
      {
        id: kind,
        type: "fill",
        source: kind,
        filter: polygon,
        layout: { visibility: "none" },
        paint: {
          "fill-color": fill,
          "fill-opacity": kind === "buildingEnergy" ? 0.75 : 0.45,
        },
      },
      before,
    );
    map.addLayer(
      {
        id: `${kind}-outline`,
        type: "line",
        source: kind,
        filter: polygon,
        layout: { visibility: "none" },
        paint: {
          "line-color": kind === "populationDensity" ? "#8c78a1" : fill,
          "line-width": kind === "populationDensity" ? 0.25 : 1,
        },
      },
      before,
    );
    if (kind === "shelters")
      installMapMarkerLayer(map, kind, { id: `${kind}-stop-icons` });
  }
}

const number = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 });
export function communityInspection(
  p: Record<string, unknown>,
): OverlayInspection {
  const facts: { label: string; value: string }[] = [];
  const add = (label: string, key: string, suffix = "") => {
    if (p[key] !== undefined && p[key] !== null && p[key] !== "")
      facts.push({
        label,
        value:
          (typeof p[key] === "number"
            ? number.format(p[key])
            : String(p[key])) + suffix,
      });
  };
  add("Energoefektivitātes klase", "energyClass");
  add("Apkure sertifikātā", "heatingKwhM2Year", " kWh/m² gadā");
  add("Sertifikāts", "documentNumber");
  add("Izsniegts", "issuedAt");
  add("Derīgs līdz", "expiresAt");
  add("Kadastra apzīmējums", "cadastralReference");
  add("Iedzīvotāji", "populationLabel");
  add("Gads", "year");
  add("Šūnas platība", "cellKm2", " km²");
  if (p.status)
    facts.push({
      label: "Statuss",
      value:
        (
          {
            existing: "Esošs",
            planned: "Plānots",
            unknown: "Avotā nav precizēts",
          } as Record<string, string>
        )[String(p.status)] ?? String(p.status),
    });
  add("Veids", "infrastructureType");
  add("Maršruts", "routeName");
  add("Maršruti", "routes");
  add("Operators", "operator");
  add("Kategorija", "category");
  add("Kadastra apzīmējums", "cadastralId");
  add("Adrese", "address");
  add("Apkaime", "neighbourhood");
  add("Plānotā ietilpība", "capacity", " cilvēki");
  add("Piezīmes", "notes");
  return {
    items: [
      {
        id: String(p.id),
        title: String(p.title || "Kartes objekts"),
        facts,
        detail: stopDetail(p),
      },
    ],
    limited: false,
  };
}
