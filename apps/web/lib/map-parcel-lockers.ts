import type {
  ExpressionSpecification,
  GeoJSONSourceSpecification,
  Map,
} from "maplibre-gl";
import type { OverlayInspection } from "./map-overlays";

/**
 * Okabe–Ito colours stay distinguishable with the common colour-vision
 * deficiencies; every marker also carries its carrier letter when zoomed in,
 * and the legend repeats the letter, so colour is never the only cue.
 */
export const PARCEL_CARRIERS = {
  omniva: {
    label: "Omniva",
    letter: "O",
    color: "#E69F00",
    ink: "#1f1f1f",
    website: "https://www.omniva.lv/",
  },
  venipak: {
    label: "Venipak",
    letter: "V",
    color: "#CC79A7",
    ink: "#1f1f1f",
    website: "https://www.venipak.lv/",
  },
  smartposti: {
    label: "SmartPosti",
    letter: "S",
    color: "#009E73",
    ink: "#1f1f1f",
    website: "https://www.smartposti.lv/",
  },
  latvijasPasts: {
    label: "Latvijas Pasts",
    letter: "L",
    color: "#0072B2",
    ink: "#ffffff",
    website: "https://pasts.lv/",
  },
} as const;
export type ParcelCarrier = keyof typeof PARCEL_CARRIERS;
const CARRIER_KEYS = Object.keys(PARCEL_CARRIERS) as ParcelCarrier[];

export const PARCEL_KINDS = {
  locker: "Pakomāts",
  pickupPoint: "Saņemšanas punkts (ar personālu)",
  postOffice: "Pasta nodaļa",
} as const;

export const PARCEL_LAYERS = {
  parcelLockers: {
    type: "geojson" as const,
    dataScope: "national" as const,
    label: "Pakomāti",
    group: "Apkārtne",
    minzoom: 0,
    dataUrl: "/api/v1/map/parcel-lockers/parcelLockers.geojson",
    color: PARCEL_CARRIERS.omniva.color,
    sourceUrl: "/api/v1/map/parcel-lockers/manifest.json",
    attribution: "Omniva · Venipak · SmartPosti · Latvijas Pasts",
    description:
      "Pakomāti un Venipak saņemšanas punkti ar personālu no pārvadātāju pašu publiskajām atrašanās vietu plūsmām. DPD, Unisend un uDrop saraksti nav publiski pieejami bez līguma vai nav publicēti, tāpēc to pakomāti nav rādīti; Latvijas Pasta sarakstā iekļautie Unisend pakomāti ir atzīmēti. Darba laiks — kā norādīts avotā; brīvo šūnu skaits nav zināms. Dati atjaunoti manuāli; katra pārvadātāja avota datums redzams zemāk.",
  },
};
export type ParcelLayerKind = keyof typeof PARCEL_LAYERS;
export function isParcelLayer(kind: string): kind is ParcelLayerKind {
  return Object.hasOwn(PARCEL_LAYERS, kind);
}

export type ParcelCarrierMetadata = {
  label: string;
  count: number;
  kinds: Partial<Record<keyof typeof PARCEL_KINDS, number>>;
  status: "ok" | "stale" | "missing";
  lastAttemptAt?: string;
  error?: string;
  source: {
    url: string;
    website: string;
    fetchedAt: string;
    updatedAt?: string;
    lastModified?: string;
    terms?: string;
    usedBy?: string;
  };
};
export type ParcelMetadata = {
  count: number;
  builtAt: string;
  bounds?: [number, number, number, number];
  kinds: Record<keyof typeof PARCEL_KINDS, number>;
  carriers: Partial<Record<ParcelCarrier, ParcelCarrierMetadata>>;
  unavailable?: Partial<
    Record<ParcelCarrier, { label: string; status: string }>
  >;
  excluded?: Record<string, string>;
};

/** Ids of every style layer drawing the parcel-locker source. */
export function parcelLayerIds(kind: string) {
  return isParcelLayer(kind)
    ? [`${kind}-clusters`, `${kind}-cluster-count`, kind, `${kind}-labels`]
    : [];
}

export const PARCEL_SOURCE_OPTIONS: Pick<
  GeoJSONSourceSpecification,
  "cluster" | "clusterMaxZoom" | "clusterRadius"
> = {
  // Matches the explorer's other grouped markers: a click on a group zooms in.
  cluster: true,
  clusterMaxZoom: 11,
  clusterRadius: 42,
};

const byCarrier = (
  pick: (carrier: (typeof PARCEL_CARRIERS)[ParcelCarrier]) => string,
  fallback: string,
) =>
  [
    "match",
    ["get", "carrier"],
    ...CARRIER_KEYS.flatMap((key) => [key, pick(PARCEL_CARRIERS[key])]),
    fallback,
  ] as unknown as ExpressionSpecification;

const pickup: ExpressionSpecification = [
  "==",
  ["get", "locationType"],
  "pickupPoint",
];

export function installParcelLockerLayers(map: Map, kind: ParcelLayerKind) {
  const grouped: ExpressionSpecification = ["has", "point_count"];
  map.addLayer({
    id: `${kind}-clusters`,
    type: "circle",
    source: kind,
    filter: grouped,
    layout: { visibility: "none" },
    paint: {
      "circle-color": "#38504a",
      "circle-opacity": 0.88,
      "circle-stroke-color": "#fff",
      "circle-stroke-width": 1.5,
      "circle-radius": [
        "step",
        ["get", "point_count"],
        11,
        10,
        14,
        50,
        18,
        200,
        23,
      ],
    },
  });
  map.addLayer({
    id: `${kind}-cluster-count`,
    type: "symbol",
    source: kind,
    filter: grouped,
    layout: {
      visibility: "none",
      "text-field": ["get", "point_count_abbreviated"],
      "text-font": ["Noto Sans Regular"],
      "text-size": 11,
      "text-allow-overlap": true,
      "text-ignore-placement": true,
    },
    paint: { "text-color": "#fff" },
  });
  const color = byCarrier((carrier) => carrier.color, "#677d83");
  map.addLayer({
    id: kind,
    type: "circle",
    source: kind,
    filter: ["!", grouped],
    layout: { visibility: "none" },
    paint: {
      // Staffed pickup points are rings; lockers are solid discs.
      "circle-color": ["case", pickup, "#fff", color],
      "circle-stroke-color": ["case", pickup, color, "#fff"],
      "circle-stroke-width": ["case", pickup, 2.6, 1.4],
      "circle-radius": [
        "interpolate",
        ["linear"],
        ["zoom"],
        6,
        3.5,
        12,
        5.5,
        13,
        7.5,
        17,
        9,
      ],
    },
  });
  map.addLayer({
    id: `${kind}-labels`,
    type: "symbol",
    source: kind,
    minzoom: 13,
    filter: ["!", grouped],
    layout: {
      visibility: "none",
      "text-field": byCarrier((carrier) => carrier.letter, "?"),
      "text-font": ["Noto Sans Regular"],
      "text-size": 9.5,
      "text-allow-overlap": true,
      "text-ignore-placement": true,
    },
    paint: {
      "text-color": [
        "case",
        pickup,
        "#1f1f1f",
        byCarrier((carrier) => carrier.ink, "#fff"),
      ],
    },
  });
}

/** Popup facts with Latvian labels; unknown values are left out, never guessed. */
export function parcelLockerInspection(
  p: Record<string, unknown>,
): OverlayInspection {
  const carrierKey = String(p.carrier);
  const carrier = Object.hasOwn(PARCEL_CARRIERS, carrierKey)
    ? PARCEL_CARRIERS[carrierKey as ParcelCarrier]
    : undefined;
  const facts: { label: string; value: string }[] = [];
  const add = (label: string, value: unknown) => {
    if (typeof value === "string" && value.trim())
      facts.push({ label, value: value.trim() });
  };
  add("Pārvadātājs", carrier?.label);
  add(
    "Veids",
    PARCEL_KINDS[String(p.locationType) as keyof typeof PARCEL_KINDS],
  );
  if (typeof p.owner === "string" && p.owner)
    add("Pakomāta tīkls", `${p.owner} · Latvijas Pasta partneris`);
  add(
    "Adrese",
    [p.address, [p.postalCode, p.city].filter(Boolean).join(" ")]
      .filter((part) => typeof part === "string" && part)
      .join(", "),
  );
  add("Darba laiks", p.hours);
  add("Novietojums", p.placement);
  add("Piezīmes", p.note);
  if (carrier) add("Avots", `${carrier.label} publiskā atrašanās vietu plūsma`);
  return {
    items: [
      {
        id: String(p.id),
        title: String(p.title || "Pakomāts"),
        facts,
        url: carrier?.website,
      },
    ],
    limited: false,
  };
}

const count = new Intl.NumberFormat("lv-LV");
/** Latvian agreement: 1, 21, 101 … take the singular; 11 does not. */
const plural = (n: number, one: string, many: string) =>
  `${count.format(n)} ${n % 10 === 1 && n % 100 !== 11 ? one : many}`;
export function parcelSummary(metadata?: ParcelMetadata) {
  if (!metadata) return "";
  const pickups = metadata.kinds.pickupPoint ?? 0;
  return [
    plural(metadata.kinds.locker ?? 0, "pakomāts", "pakomāti"),
    pickups ? plural(pickups, "saņemšanas punkts", "saņemšanas punkti") : "",
  ]
    .filter(Boolean)
    .join(" · ");
}

/** Carriers in legend order with their counts; absent carriers stay absent. */
export function parcelLegend(metadata?: ParcelMetadata) {
  return CARRIER_KEYS.map((key) => ({
    key,
    ...PARCEL_CARRIERS[key],
    count: metadata?.carriers[key]?.count,
    status: metadata?.carriers[key]?.status,
  }));
}
