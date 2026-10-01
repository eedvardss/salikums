/** Official VZD INSPIRE provenance; requests use the bounded, cached same-origin adapter. */
export const CADASTRAL_LAYERS = {
  parcels: {
    layer: "CP.CadastralParcel",
    endpoint:
      "https://geo-dpps.viss.gov.lv/api/DPPSPackage/client/Zemes_vien_296_ko1IlI/818190b9-5cfd-4435-9707-17ca24f22de5",
  },
  buildings: {
    layer: "BU.Building",
    endpoint:
      "https://geo-dpps.viss.gov.lv/api/DPPSPackage/client/Ekas_un_bu_219_tpaJSL/aa10065e-0b8f-43b9-a40e-4834058ae5c4",
  },
};
export function cadastralTile(kind: keyof typeof CADASTRAL_LAYERS) {
  return `/api/v1/map/cadastre/${kind}/{z}/{x}/{y}.png?v=256`;
}
export async function inspectCadastre(
  kind: keyof typeof CADASTRAL_LAYERS,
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

/** Local official snapshot: geometry is already WGS84, not the WMS CRS. */
export async function inspectVectorCadastre(
  kind: "parcels" | "buildings",
  reference: string,
  signal: AbortSignal,
): Promise<Record<string, unknown> | null> {
  const response = await fetch(
    `/api/v1/map/cadastre/vector/object/${kind}/${encodeURIComponent(reference)}`,
    { signal },
  );
  if (!response.ok) throw new Error("VZD snapshot unavailable");
  const feature = await response.json();
  return { ...feature.properties, _geometry: feature.geometry };
}
