export type RealityScene = {
  id: string;
  name: string;
  bounds: [number, number, number, number];
  tileset: string;
};
export type RealityStatus =
  "off" | "zoom" | "outside" | "loading" | "ready" | "error";

/** No 3D payload at country zoom; load only nearby intersecting datasets. */
export function visibleRealityScenes(
  scenes: RealityScene[],
  bounds: number[],
  zoom: number,
) {
  if (zoom < 14) return [];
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
    .slice(0, 6);
}
