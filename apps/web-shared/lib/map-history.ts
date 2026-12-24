// LKS-92 / Latvia TM (EPSG:3059): GRS80, lon_0=24, k=.9996,
// x_0=500000, y_0=-6000000. Standard transverse-Mercator series.
const A = 6378137;
const E2 = 0.006694380022900787;
const K = 0.9996;
const RAD = Math.PI / 180;
export const HISTORY_RESOLUTIONS = [
  529.1677250021168, 264.5838625010584, 198.43789687579377, 132.2919312505292,
  66.1459656252646, 26.458386250105836, 13.229193125052918, 6.614596562526459,
  2.6458386250105836, 1.3229193125052918, 0.5291677250021167,
  0.26458386250105836,
];
export function toLks(lon: number, lat: number): [number, number] {
  const p = lat * RAD,
    l = (lon - 24) * RAD;
  const ep = E2 / (1 - E2),
    n = A / Math.sqrt(1 - E2 * Math.sin(p) ** 2);
  const t = Math.tan(p) ** 2,
    c = ep * Math.cos(p) ** 2,
    a = Math.cos(p) * l;
  const m =
    A *
    ((1 - E2 / 4 - (3 * E2 ** 2) / 64 - (5 * E2 ** 3) / 256) * p -
      ((3 * E2) / 8 + (3 * E2 ** 2) / 32 + (45 * E2 ** 3) / 1024) *
        Math.sin(2 * p) +
      ((15 * E2 ** 2) / 256 + (45 * E2 ** 3) / 1024) * Math.sin(4 * p) -
      ((35 * E2 ** 3) / 3072) * Math.sin(6 * p));
  return [
    500000 +
      K *
        n *
        (a +
          ((1 - t + c) * a ** 3) / 6 +
          ((5 - 18 * t + t * t + 72 * c - 58 * ep) * a ** 5) / 120),
    -6000000 +
      K *
        (m +
          n *
            Math.tan(p) *
            ((a * a) / 2 +
              ((5 - t + 9 * c + 4 * c * c) * a ** 4) / 24 +
              ((61 - 58 * t + t * t + 600 * c - 330 * ep) * a ** 6) / 720)),
  ];
}
export function fromLks(x: number, y: number): [number, number] {
  const mu =
    (y + 6000000) /
    K /
    (A * (1 - E2 / 4 - (3 * E2 ** 2) / 64 - (5 * E2 ** 3) / 256));
  const e1 = (1 - Math.sqrt(1 - E2)) / (1 + Math.sqrt(1 - E2));
  const p =
    mu +
    ((3 * e1) / 2 - (27 * e1 ** 3) / 32) * Math.sin(2 * mu) +
    ((21 * e1 ** 2) / 16 - (55 * e1 ** 4) / 32) * Math.sin(4 * mu) +
    ((151 * e1 ** 3) / 96) * Math.sin(6 * mu) +
    ((1097 * e1 ** 4) / 512) * Math.sin(8 * mu);
  const ep = E2 / (1 - E2),
    c = ep * Math.cos(p) ** 2,
    t = Math.tan(p) ** 2;
  const n = A / Math.sqrt(1 - E2 * Math.sin(p) ** 2),
    r = (A * (1 - E2)) / (1 - E2 * Math.sin(p) ** 2) ** 1.5,
    d = (x - 500000) / (n * K);
  const lat =
    p -
    ((n * Math.tan(p)) / r) *
      ((d * d) / 2 -
        ((5 + 3 * t + 10 * c - 4 * c * c - 9 * ep) * d ** 4) / 24 +
        ((61 + 90 * t + 298 * c + 45 * t * t - 252 * ep - 3 * c * c) * d ** 6) /
          720);
  const lon =
    24 * RAD +
    (d -
      ((1 + 2 * t + c) * d ** 3) / 6 +
      ((5 - 2 * c + 28 * t - 3 * c * c + 8 * ep + 24 * t * t) * d ** 5) / 120) /
      Math.cos(p);
  return [lon / RAD, lat / RAD];
}
// Top-left origin of the LĢIA cached tile grid, LKS-92 metres.
const GRID_LEFT = -5120900;
const GRID_TOP = 3998100;
/** Ground width of one 512px tile at a cache level, metres. */
export const historyTileSpan = (level: number) =>
  HISTORY_RESOLUTIONS[level] * 512;
/** Column and row of the tile containing an LKS-92 point. */
export function historyTileAt(
  x: number,
  y: number,
  span: number,
): [number, number] {
  return [
    Math.floor((x - GRID_LEFT) / span),
    Math.floor((GRID_TOP - y) / span),
  ];
}
/** LKS-92 position of a (possibly fractional) tile column and row. */
export function historyTilePosition(
  column: number,
  row: number,
  span: number,
): [number, number] {
  return [GRID_LEFT + column * span, GRID_TOP - row * span];
}
export function historyTileCorners(
  level: number,
  row: number,
  column: number,
): [[number, number], [number, number], [number, number], [number, number]] {
  const span = historyTileSpan(level);
  const [x, y] = historyTilePosition(column, row, span);
  return [
    fromLks(x, y),
    fromLks(x + span, y),
    fromLks(x + span, y - span),
    fromLks(x, y - span),
  ];
}
