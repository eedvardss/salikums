export type RealityScene = {
  id: string;
  name: string;
  bounds: [number, number, number, number];
  tileset: string;
};
export type RealityStatus =
  "off" | "zoom" | "outside" | "loading" | "ready" | "error";

export const MAX_REALITY_SCENES = 16;
/** Riga is under ~45px wide below this; the overview model covers everything above it. */
export const MIN_REALITY_ZOOM = 7;
const DETAILED_ZOOM = 13;

/**
 * Screen-space error tolerance by zoom. Detail is only worth fetching once it can
 * be seen, so zoomed-out cities stay on the overview tile of each scene.
 */
export function sseForZoom(zoom: number, sharp = 6) {
  if (!Number.isFinite(zoom) || zoom >= 16) return sharp;
  return Math.min(1e5, sharp * 2 ** ((16 - zoom) * 1.6));
}

/** No 3D payload at country zoom; load only nearby intersecting datasets. */
export function visibleRealityScenes(
  scenes: RealityScene[],
  bounds: number[],
  zoom: number,
) {
  if (zoom < MIN_REALITY_ZOOM) return [];
  const [w, s, e, n] = bounds;
  const cx = (w + e) / 2,
    cy = (s + n) / 2;
  return scenes
    .filter(({ bounds: b }) => b[0] <= e && b[2] >= w && b[1] <= n && b[3] >= s)
    .sort((a, b) => {
      const distance = (v: RealityScene) =>
        Math.hypot(
          (v.bounds[0] + v.bounds[2]) / 2 - cx,
          (v.bounds[1] + v.bounds[3]) / 2 - cy,
        );
      return distance(a) - distance(b);
    })
    .slice(0, zoom < DETAILED_ZOOM ? scenes.length : MAX_REALITY_SCENES);
}

/** A tilted camera sees far beyond getBounds(); pad it so horizon scenes load early. */
export function paddedViewBounds(map: {
  getBounds(): {
    getWest(): number;
    getSouth(): number;
    getEast(): number;
    getNorth(): number;
  };
  getPitch(): number;
}): [number, number, number, number] {
  const b = map.getBounds();
  const pad = 0.25 + (map.getPitch() / 60) * 0.75;
  const w = b.getEast() - b.getWest();
  const h = b.getNorth() - b.getSouth();
  return [
    b.getWest() - w * pad,
    b.getSouth() - h * pad,
    b.getEast() + w * pad,
    b.getNorth() + h * pad,
  ];
}

let catalog: Promise<RealityScene[]> | undefined;

/** One shared request: prefetched with Foto karte, reused by every 3D toggle. */
export function loadRealityCatalog(): Promise<RealityScene[]> {
  catalog ??= fetch("/api/v1/map/reality/catalog?v=4", { cache: "no-store" })
    .then((response) => {
      if (!response.ok) throw new Error("3D catalog unavailable");
      return response.json() as Promise<RealityScene[]>;
    })
    .catch((error) => {
      catalog = undefined;
      throw error;
    });
  return catalog;
}

/** Warm the catalog and the renderer chunk before 3D is asked for. */
export function prefetchReality() {
  void loadRealityCatalog().catch(() => {});
  void import("./map-reality-renderer").catch(() => {});
}

/**
 * Hide the plain extruded buildings where a textured model is already drawn.
 * `within` cannot test polygons, but `distance` can: a hatch of parallel lines
 * (spacing < 2 x radius) inside each covered rectangle stands in for its area.
 */
export function coverageFilter(
  covered: [number, number, number, number][],
  radius = 50,
): ["!=" | ">", unknown, unknown] | null {
  if (!covered.length) return null;
  const spacing = radius * 1.6;
  const lines: [number, number][][] = [];
  for (const [west, south, east, north] of covered) {
    const midLat = (south + north) / 2;
    const dLat = (radius / 111320) * 1;
    const dLng = radius / (111320 * Math.cos((midLat * Math.PI) / 180));
    const w = west + dLng;
    const e = east - dLng;
    const step = spacing / 111320;
    if (e <= w) continue;
    for (let y = south + dLat; y <= north - dLat; y += step)
      lines.push([
        [w, y],
        [e, y],
      ]);
  }
  if (!lines.length) return null;
  return [
    ">",
    ["distance", { type: "MultiLineString", coordinates: lines }],
    radius,
  ];
}
