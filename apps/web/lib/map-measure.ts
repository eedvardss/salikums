type Point = [number, number];
type Vector = [number, number, number];

// Mean Earth radius, metres. These are spherical map measurements, not surveys.
const EARTH_RADIUS = 6_371_008.8;
const RADIANS = Math.PI / 180;
const FULL_SPHERE = 4 * Math.PI;

function longitude(value: number) {
  return (((value % 360) + 540) % 360) - 180;
}

function valid(point: Point) {
  return (
    Number.isFinite(point?.[0]) &&
    Number.isFinite(point?.[1]) &&
    Math.abs(point[1]) <= 90
  );
}

/** Sum of shortest great-circle segments in metres; the path stays open. */
export function pathDistance(points: readonly Point[]): number {
  if (!points.every(valid)) return NaN;
  let distance = 0;
  for (let i = 1; i < points.length; i++) {
    const before = points[i - 1];
    const after = points[i];
    const latitude = (after[1] - before[1]) * RADIANS;
    const deltaLongitude =
      longitude(longitude(after[0]) - longitude(before[0])) * RADIANS;
    const haversine =
      Math.sin(latitude / 2) ** 2 +
      Math.cos(before[1] * RADIANS) *
        Math.cos(after[1] * RADIANS) *
        Math.sin(deltaLongitude / 2) ** 2;
    const clamped = Math.max(0, Math.min(1, haversine));
    distance +=
      2 * EARTH_RADIUS * Math.atan2(Math.sqrt(clamped), Math.sqrt(1 - clamped));
  }
  return distance;
}

function vector([lng, lat]: Point): Vector {
  const lambda = longitude(lng) * RADIANS;
  const phi = lat * RADIANS;
  // All longitudes at a pole describe the same point.
  if (lat === 90 || lat === -90) return [0, 0, Math.sign(lat)];
  const cos = Math.cos(phi);
  return [cos * Math.cos(lambda), cos * Math.sin(lambda), Math.sin(phi)];
}

function dot(a: Vector, b: Vector) {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}

function locallyCollinear(vertices: Vector[], reference: Vector) {
  // A complete great-circle ring bounds a hemisphere, not zero area.
  if (!vertices.every((vertex) => dot(vertex, reference) > 0)) return false;
  const a = vertices[0];
  let normal: Vector = [0, 0, 0];
  let length = 0;
  for (const b of vertices.slice(1)) {
    const dx = b[0] - a[0],
      dy = b[1] - a[1],
      dz = b[2] - a[2];
    const cross: Vector = [
      a[1] * dz - a[2] * dy,
      a[2] * dx - a[0] * dz,
      a[0] * dy - a[1] * dx,
    ];
    const norm = Math.hypot(...cross);
    if (norm > length) {
      normal = cross;
      length = norm;
    }
  }
  if (length < 1e-12) return true;
  return vertices.every(
    (b) =>
      Math.abs(
        (b[0] - a[0]) * normal[0] +
          (b[1] - a[1]) * normal[1] +
          (b[2] - a[2]) * normal[2],
      ) /
        length <
      1e-14,
  );
}

function triangleAngle(a: Vector, b: Vector, c: Vector) {
  // a · ((b-a) × (c-a)) equals a · (b × c), with less cancellation
  // for metre-sized polygons. Van Oosterom–Strackee signed solid angle.
  const bx = b[0] - a[0],
    by = b[1] - a[1],
    bz = b[2] - a[2];
  const cx = c[0] - a[0],
    cy = c[1] - a[1],
    cz = c[2] - a[2];
  const determinant =
    a[0] * (by * cz - bz * cy) +
    a[1] * (bz * cx - bx * cz) +
    a[2] * (bx * cy - by * cx);
  const denominator = 1 + dot(a, b) + dot(b, c) + dot(c, a);
  // This reference produces an ambiguous hemisphere triangle; try another.
  if (Math.hypot(determinant, denominator) < 1e-14) return NaN;
  return 2 * Math.atan2(determinant, denominator);
}

/**
 * Smaller enclosed area of a simple, single-ring great-circle polygon, m².
 * Closes the ring automatically and accepts either winding/date-line crossing.
 * Invalid coordinates or antipodal edges return NaN: their area is undefined.
 * Self-intersections and holes are outside this helper's contract.
 */
export function polygonArea(points: readonly Point[]): number {
  if (!points.every(valid)) return NaN;
  if (points.length < 3) return 0;
  const vertices = points.map(vector);
  for (let i = 0; i < vertices.length; i++) {
    const a = vertices[i],
      b = vertices[(i + 1) % vertices.length];
    if (Math.hypot(a[0] + b[0], a[1] + b[1], a[2] + b[2]) < 1e-12) return NaN;
  }

  const sum = vertices.reduce<Vector>(
    (result, value) => [
      result[0] + value[0],
      result[1] + value[1],
      result[2] + value[2],
    ],
    [0, 0, 0],
  );
  const norm = Math.hypot(...sum);
  const references: Vector[] =
    norm > 1e-12 ? [[sum[0] / norm, sum[1] / norm, sum[2] / norm]] : [];
  if (references.length && locallyCollinear(vertices, references[0])) return 0;
  references.push([1, 0, 0], [0, 1, 0], [0, 0, 1]);

  for (const reference of references) {
    let angle = 0;
    let compensation = 0;
    for (let i = 0; i < vertices.length; i++) {
      const triangle = triangleAngle(
        reference,
        vertices[i],
        vertices[(i + 1) % vertices.length],
      );
      if (!Number.isFinite(triangle)) {
        angle = NaN;
        break;
      }
      // Compensated accumulation for long paths and concave rings.
      const adjusted = triangle - compensation;
      const next = angle + adjusted;
      compensation = next - angle - adjusted;
      angle = next;
    }
    if (!Number.isFinite(angle)) continue;
    const absolute = Math.abs(angle) % FULL_SPHERE;
    const minorAngle = Math.min(absolute, FULL_SPHERE - absolute);
    return minorAngle * EARTH_RADIUS ** 2;
  }
  return NaN;
}

export type MeasureMode = "distance" | "area";
const measurementFormat = new Intl.NumberFormat("lv-LV", {
  maximumFractionDigits: 1,
});

/** Distance in m/km or area in m²/ha; "—" when the shape has no defined size. */
export function formatMeasurement(mode: MeasureMode, points: readonly Point[]) {
  const value =
    mode === "distance" ? pathDistance(points) : polygonArea(points);
  if (!Number.isFinite(value)) return "—";
  if (mode === "distance")
    return value < 1000
      ? `${measurementFormat.format(value)} m`
      : `${measurementFormat.format(value / 1000)} km`;
  return value < 10000
    ? `${measurementFormat.format(value)} m²`
    : `${measurementFormat.format(value / 10000)} ha`;
}

/** Vertices, the measured line/area and the dashed segment to the cursor. */
export function measurementFeatures(
  mode: MeasureMode,
  points: readonly Point[],
  cursor: Point | null,
  finished: boolean,
): GeoJSON.Feature[] {
  const feature = (
    geometry: GeoJSON.Geometry,
    properties: GeoJSON.GeoJsonProperties = {},
  ): GeoJSON.Feature => ({ type: "Feature", properties, geometry });
  const features = points.map((point) =>
    feature({ type: "Point", coordinates: [...point] }),
  );
  const first = points[0];
  const last = points[points.length - 1];
  const live = points.length && cursor ? [...points, cursor] : [...points];
  if (mode === "area" && live.length > 2)
    features.push(
      feature({ type: "Polygon", coordinates: [[...live, live[0]]] }),
    );
  if (points.length > 1)
    features.push(feature({ type: "LineString", coordinates: [...points] }));
  if (points.length && cursor)
    features.push(
      feature(
        {
          type: "LineString",
          coordinates:
            mode === "area" && points.length > 1
              ? [last, cursor, first]
              : [last, cursor],
        },
        { preview: true },
      ),
    );
  else if (mode === "area" && points.length > 2)
    features.push(
      feature(
        { type: "LineString", coordinates: [last, first] },
        { preview: !finished },
      ),
    );
  return features;
}
