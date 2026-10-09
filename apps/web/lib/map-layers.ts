/** VZD INSPIRE cadastre layers, served through the same-origin adapter. */
export type CadastralKind = "parcels" | "buildings";
/** Raster tile coverage of the official Latvian services. */
export const LATVIA_TILE_BOUNDS: [number, number, number, number] = [
  20.9, 55.6, 28.3, 58.15,
];
export function cadastralTile(kind: CadastralKind) {
  return `/api/v1/map/cadastre/${kind}/{z}/{x}/{y}.png?v=256`;
}
export async function inspectCadastre(
  kind: CadastralKind,
  lng: number,
  lat: number,
  signal: AbortSignal,
): Promise<Record<string, unknown> | null> {
  const params = new URLSearchParams({ lng: String(lng), lat: String(lat) });
  const response = await fetch(
    `/api/v1/map/cadastre/${kind}/inspect?${params}`,
    { signal },
  );
  if (!response.ok) throw new Error("VZD unavailable");
  const data = await response.json();
  if (!Array.isArray(data.features)) throw new Error("Invalid VZD response");
  const feature = data.features[0];
  if (!feature?.properties) return null;
  const geometry = feature.geometry || feature.properties.geom;
  return { ...feature.properties, _geometry: mercatorGeometry(geometry) };
}

/** The WMS returns projected metres even in its JSON feature geometry. */
export function mercatorGeometry(geometry: unknown): GeoJSON.Geometry | null {
  if (!geometry || typeof geometry !== "object") return null;
  const candidate = geometry as { type?: string; coordinates?: unknown };
  if (candidate.type !== "Polygon" && candidate.type !== "MultiPolygon")
    return null;
  const convert = (value: unknown): unknown => {
    if (!Array.isArray(value)) throw new Error("Invalid geometry");
    if (typeof value[0] === "number") {
      const [x, y] = value;
      if (!Number.isFinite(x) || !Number.isFinite(y))
        throw new Error("Invalid point");
      return [
        ((x / 6378137) * 180) / Math.PI,
        ((2 * Math.atan(Math.exp(y / 6378137)) - Math.PI / 2) * 180) / Math.PI,
      ];
    }
    return value.map(convert);
  };
  try {
    return {
      type: candidate.type,
      coordinates: convert(candidate.coordinates),
    } as GeoJSON.Geometry;
  } catch {
    return null;
  }
}
