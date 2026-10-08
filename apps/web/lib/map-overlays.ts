import restrictionCodes from "./restriction-codes.json" with { type: "json" };

/** Official TAPIS gateway; bounded GetMap/GetFeatureInfo verified 2026-10-01. */
const TAPIS_ENDPOINT =
  "https://geo-dpps.viss.gov.lv/api/DPPSPackage/client/Teritorija_451_GKJOzb/96f059e4-9ed2-479c-976f-dcbed668972f";
const TAPIS_SOURCE =
  "https://data.gov.lv/dati/dataset/teritorijas-attstbas-plnoanas-informcijas-sistmas-tapis-eotelpiskie-dati-wms";
const LIMIT = 6;

function overlay(
  kind: string,
  layer: string,
  label: string,
  description: string,
  minzoom: number,
  filter?: string,
) {
  return {
    layer,
    label,
    description:
      description +
      (kind === "zoning"
        ? ""
        : " Latvijas pārskatā teritorijas parādītas vienā slāņa krāsā; tuvinot redzami avota detalizētie apzīmējumi."),
    group: "Teritorijas plānojums",
    filter,
    sourceUrl: TAPIS_SOURCE,
    attribution: "TAPIS / VDAA · CC0",
    // 900913 is the service's advertised Web Mercator alias.
    tileUrl: `/api/v1/map/planning/${kind}/{z}/{x}/{y}.png`,
    legendUrl: `${TAPIS_ENDPOINT}?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetLegendGraphic&LAYER=${layer}&FORMAT=image/png`,
    minzoom,
  };
}

export const MAP_OVERLAYS = {
  zoning: overlay(
    "zoning",
    "funkcionalais_zonejums",
    "Zonējums",
    "TAPIS funkcionālais zonējums. Klikšķiniet kartē, lai skatītu zonas kodu un plānošanas dokumentu.",
    4,
  ),
  restrictions: overlay(
    "restrictions",
    "apgrutinatas_teritorijas",
    "Apgrūtinājumi",
    "TAPIS plānošanas dokumentu apgrūtinātās teritorijas. Slānis neatspoguļo visus ATIS vai Kadastra apgrūtinājumus.",
    4,
  ),
  specialConditions: overlay(
    "specialConditions",
    "teritorijas_ar_ipasiem_noteikumiem",
    "Īpašie noteikumi",
    "TAPIS teritorijas ar īpašiem noteikumiem (TIN). Nosacījumus pārbaudiet norādītajā plānošanas dokumentā.",
    4,
  ),
  riskZones: overlay(
    "riskZones",
    "riska_teritorijas",
    "Riska teritorijas",
    "TAPIS plānošanas dokumentos norādītās riska teritorijas. Slānis nav aktuālo negadījumu vai visu vides risku uzskaitījums.",
    4,
  ),
  localPlans: overlay(
    "localPlans",
    "speka_esosu_planojumu_teritorijas",
    "Lokālplānojumi",
    "Spēkā esošo lokālplānojumu robežas pēc TAPIS dokumenta veida koda 40603. Klikšķini teritorijā, lai skatītu dokumentu un tā datumu.",
    4,
    "kods='40603'",
  ),
  detailedPlans: overlay(
    "detailedPlans",
    "speka_esosu_planojumu_teritorijas",
    "Detālplānojumi",
    "Spēkā esošo detālplānojumu robežas pēc TAPIS dokumenta veida koda 40605. Robeža pati par sevi nenosaka atļauto apbūvi; pārbaudi dokumentu.",
    4,
    "kods='40605'",
  ),
};

export type MapOverlayKind = keyof typeof MAP_OVERLAYS;
export type OverlayInspection = {
  items: {
    id: string;
    title: string;
    facts: { label: string; value: string }[];
    url?: string;
    classificationUrl?: string;
  }[];
  limited: boolean;
};

function scalar(value: unknown): string | null {
  if (typeof value === "string") return value.trim().slice(0, 1200) || null;
  if (typeof value === "number" && Number.isFinite(value)) return String(value);
  return null;
}

function date(value: unknown): string | null {
  const text = scalar(value);
  const match = text?.match(/^(\d{4})-(\d{2})-(\d{2})(?:Z|T|$)/);
  return match ? `${match[3]}.${match[2]}.${match[1]}.` : null;
}

/** Only allowlisted public planning fields; never expose raw provider HTML or people fields. */
export function parseOverlayInspection(
  kind: MapOverlayKind,
  data: unknown,
): OverlayInspection {
  if (!data || typeof data !== "object" || !("features" in data))
    throw new Error("Nederīga TAPIS atbilde");
  const features = data.features;
  if (!Array.isArray(features)) throw new Error("Nederīga TAPIS atbilde");
  const items: OverlayInspection["items"] = [];
  for (const [index, feature] of features.slice(0, LIMIT).entries()) {
    if (!feature || typeof feature !== "object")
      throw new Error("Nederīga TAPIS atbilde");
    const p = feature.properties;
    if (!p || typeof p !== "object" || Array.isArray(p))
      throw new Error("Nederīga TAPIS atbilde");
    const facts: OverlayInspection["items"][number]["facts"] = [];
    const add = (label: string, value: string | null) => {
      if (value) facts.push({ label, value });
    };
    const code = scalar(p.kods);
    const restriction =
      kind === "restrictions" && code
        ? (restrictionCodes.codes as Record<string, string>)[code]
        : undefined;
    add("Apgrūtinājuma veids", restriction ?? null);
    add("Apzīmējums", scalar(p.indekss));
    add("Kods", scalar(p.kods));
    add("Teritorija", scalar(p.atvk_nos));
    add("Plānošanas dokuments", scalar(p.dok_nos) ?? scalar(p.dok_nosaukums));
    add("Dokumenta ID", scalar(p.dok_id));
    add("Dokumenta datums no", date(p.dok_datums_no));
    add("Apstiprināts", date(p.apstipr));
    add("Datu izmaiņas", date(p.ped_izmain));
    add("Piezīmes", scalar(p.piezimes));
    items.push({
      id: scalar(feature.id) ?? `${kind}-${scalar(p.tapis_id) ?? index}`,
      title:
        scalar(p.nosaukums) ??
        (restriction
          ? restriction.charAt(0).toUpperCase() + restriction.slice(1)
          : null) ??
        scalar(p.veids) ??
        scalar(p.dok_nosaukums) ??
        (kind === "restrictions" && code
          ? `Apgrūtinājums ${code} · apraksts avotā nav norādīts`
          : MAP_OVERLAYS[kind].label),
      // Construct only official document links, never render arbitrary provider URLs.
      ...(String(p.dok_id).match(/^\d+$/)
        ? { url: `https://geolatvija.lv/geo/tapis#document_${p.dok_id}` }
        : {}),
      ...(restriction ? { classificationUrl: restrictionCodes.source } : {}),
      facts,
    });
  }
  return { items, limited: features.length > LIMIT };
}

export async function inspectOverlay(
  kind: MapOverlayKind,
  lng: number,
  lat: number,
  signal: AbortSignal,
): Promise<OverlayInspection> {
  if (
    !Number.isFinite(lng) ||
    !Number.isFinite(lat) ||
    Math.abs(lng) > 180 ||
    Math.abs(lat) >= 85.051129
  )
    throw new Error("Nederīgas koordinātas");
  const { layer, filter } = MAP_OVERLAYS[kind];
  const x = (lng * 20037508.342789244) / 180;
  const y = Math.log(Math.tan(((90 + lat) * Math.PI) / 360)) * 6378137;
  const params = new URLSearchParams({
    SERVICE: "WMS",
    VERSION: "1.1.1",
    REQUEST: "GetFeatureInfo",
    LAYERS: layer,
    QUERY_LAYERS: layer,
    STYLES: "",
    SRS: "EPSG:900913",
    BBOX: [x - 32, y - 32, x + 32, y + 32].join(","),
    WIDTH: "256",
    HEIGHT: "256",
    X: "128",
    Y: "128",
    INFO_FORMAT: "application/json",
    FEATURE_COUNT: String(LIMIT + 1),
  });
  if (filter) params.set("CQL_FILTER", filter);
  const response = await fetch(`${TAPIS_ENDPOINT}?${params}`, { signal });
  if (!response.ok) throw new Error("TAPIS dati pašlaik nav pieejami");
  return parseOverlayInspection(kind, await response.json());
}
