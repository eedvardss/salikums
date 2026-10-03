import { inspectCadastre } from "./map-layers";

export type PropertyFeature = GeoJSON.Feature<
  GeoJSON.Polygon | GeoJSON.MultiPolygon,
  {
    kind: "parcels" | "buildings";
    reference: string;
    region: string;
    areaM2: number | null;
    parcelReference?: string;
    geometryDate?: string;
    sourceModified?: string;
    relation?: "source" | "spatial" | "point";
    point: { lng: number; lat: number };
  }
>;
export type PropertyContext = {
  parcel: PropertyFeature | null;
  buildings: PropertyFeature[];
  hit: { kind: "parcels" | "buildings"; reference: string } | null;
  limited: boolean;
  source: { name: string; url: string; licence: string };
};

export function isPropertyFeature(value: unknown): value is PropertyFeature {
  if (!value || typeof value !== "object") return false;
  const f = value as PropertyFeature;
  const p = f.properties;
  return (
    f.type === "Feature" &&
    ["Polygon", "MultiPolygon"].includes(f.geometry?.type) &&
    Array.isArray(f.geometry?.coordinates) &&
    !!p &&
    (p.kind === "parcels"
      ? /^\d{11}$/.test(p.reference)
      : p.kind === "buildings" && /^\d{14}$/.test(p.reference)) &&
    Number.isFinite(p.point?.lng) &&
    Number.isFinite(p.point?.lat)
  );
}

export async function fetchPropertyContext(
  point: { lng: number; lat: number },
  signal: AbortSignal,
): Promise<PropertyContext> {
  const response = await fetch(
    `/api/v1/map/property-context?${new URLSearchParams({ lng: String(point.lng), lat: String(point.lat) })}`,
    { signal },
  );
  if (!response.ok) throw new Error("Kadastra dati šobrīd nav pieejami.");
  const data = await response.json();
  if (
    (data.parcel !== null && !isPropertyFeature(data.parcel)) ||
    !Array.isArray(data.buildings) ||
    data.buildings.length > 60 ||
    !data.buildings.every(isPropertyFeature)
  )
    throw new Error("Nederīgi kadastra dati.");
  return data;
}

/** Only enrich the selected cadastral identity, never whichever house is nearby. */
export async function fetchPropertyFacts(
  feature: PropertyFeature,
  signal: AbortSignal,
) {
  const { kind, reference, point } = feature.properties;
  const facts = await inspectCadastre(kind, point.lng, point.lat, signal);
  const sourceIdentity =
    kind === "parcels"
      ? String(facts?.nationalcadastralreference ?? "")
      : String(facts?.inspireid ?? "");
  const codes: string[] =
    sourceIdentity.match(
      kind === "parcels" ? /(?<!\d)\d{11}(?!\d)/g : /(?<!\d)\d{14}(?!\d)/g,
    ) ?? [];
  return facts && codes.includes(reference) ? facts : null;
}
