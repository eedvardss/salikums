import restrictionCodes from "./restriction-codes.json" with { type: "json" };

/** Same-origin legend image for an official WMS overlay (see atlas.maps.context.gateway). */
export const gatewayLegend = (kind: string) =>
  `/api/v1/map/gateway/${kind}/legend.png`;

/** Point information from an official WMS overlay, fetched by our server. */
export async function gatewayInfo(
  kind: string,
  lng: number,
  lat: number,
  signal: AbortSignal,
  unavailable: string,
): Promise<unknown> {
  const params = new URLSearchParams({ lng: String(lng), lat: String(lat) });
  const response = await fetch(`/api/v1/map/gateway/${kind}/info?${params}`, {
    signal,
  });
  if (!response.ok) throw new Error(unavailable);
  return response.json();
}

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
        : kind === "restrictions"
          ? " Krāsa rāda apgrūtinājuma veidu pēc oficiālā klasifikatora koda."
          : kind === "specialConditions"
            ? " Krāsa rāda teritorijas grupu (TIN)."
            : " Latvijas pārskatā teritorijas parādītas vienā slāņa krāsā; tuvinot redzami avota detalizētie apzīmējumi."),
    group: "Teritorijas plānojums",
    filter,
    sourceUrl: TAPIS_SOURCE,
    attribution: "TAPIS / VDAA · CC0",
    // 900913 is the service's advertised Web Mercator alias.
    tileUrl: `/api/v1/map/planning/${kind}/{z}/{x}/{y}.png`,
    legendUrl: gatewayLegend(kind),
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
    /** Extra data the popup loads for this item (see components/map-item-detail.tsx). */
    detail?: ItemDetail;
  }[];
  limited: boolean;
};
export type ItemDetail = { type: "departures"; feed: string; stopId: string };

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

/** Reject points outside the Web Mercator world before querying a WMS. */
export function assertMercatorPoint(lng: number, lat: number) {
  if (
    !Number.isFinite(lng) ||
    !Number.isFinite(lat) ||
    Math.abs(lng) > 180 ||
    Math.abs(lat) >= 85.051129
  )
    throw new Error("Nederīgas koordinātas");
}

/** WMS 1.1.1 GetFeatureInfo at the centre of a 256px box around a point. */
export async function inspectOverlay(
  kind: MapOverlayKind,
  lng: number,
  lat: number,
  signal: AbortSignal,
): Promise<OverlayInspection> {
  assertMercatorPoint(lng, lat);
  return parseOverlayInspection(
    kind,
    await gatewayInfo(
      kind,
      lng,
      lat,
      signal,
      "TAPIS dati pašlaik nav pieejami",
    ),
  );
}
