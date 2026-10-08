import type { CircleLayerSpecification } from "maplibre-gl";

/** A group stays visible even when it contains only one isolated record. */
export function pointLayerPaint(
  color = "#216958",
): CircleLayerSpecification["paint"] {
  return {
    "circle-radius": [
      "interpolate",
      ["linear"],
      ["zoom"],
      4,
      [
        "interpolate",
        ["linear"],
        ["coalesce", ["get", "count"], 1],
        1,
        2.2,
        1000,
        3.3,
        10000,
        4.2,
      ],
      12,
      ["case", ["has", "count"], 4.5, 3],
      20,
      ["case", ["has", "count"], 5, 4],
    ],
    "circle-color": color,
    "circle-opacity": 0.92,
    "circle-stroke-color": "#ffffff",
    "circle-stroke-width": 0.8,
  };
}

export function pointLayerSummary(data: {
  features: unknown[];
  total?: number;
  mode?: string;
  limited?: boolean;
  detailComplete?: boolean;
}) {
  const count = new Intl.NumberFormat("lv-LV").format(
    data.total ?? data.features.length,
  );
  if (data.limited)
    return "Parādīta daļa objektu. Pietuvini karti, lai redzētu pārējos.";
  if (data.mode === "overview" || data.detailComplete === false)
    return `${count} objekti · grupēti kartē`;
  return `${count} objekti`;
}

/** Coincident records cannot be separated by zooming past the map maximum. */
export function groupedPointInspection(properties: Record<string, unknown>) {
  const count = Number(properties.count ?? properties.point_count);
  if (
    !(properties.cluster || properties.aggregate) ||
    !Number.isFinite(count) ||
    count < 1
  )
    return null;
  return {
    items: [
      {
        id: String(properties.id ?? "group"),
        title: `${new Intl.NumberFormat("lv-LV").format(count)} ${count === 1 ? "objekts" : "objekti"} šajā apgabalā`,
        facts: [
          {
            label: "Kartes punkts",
            value:
              "Grupēti avota ieraksti. Punkts nenorāda viena objekta precīzu atrašanās vietu.",
          },
        ],
      },
    ],
    limited: false,
  };
}

/** Inspect the marker actually hit, retaining records at the same drawn location. */
export function closestPointFeatures<T extends { geometry: GeoJSON.Geometry }>(
  features: T[],
  click: { x: number; y: number },
  project: (coordinates: [number, number]) => { x: number; y: number },
): T[] {
  let nearest: [number, number] | undefined;
  let distance = Infinity;
  for (const feature of features) {
    if (feature.geometry.type !== "Point") continue;
    const coordinates = feature.geometry.coordinates as [number, number];
    const point = project(coordinates);
    const candidate = Math.hypot(point.x - click.x, point.y - click.y);
    if (candidate < distance) {
      distance = candidate;
      nearest = coordinates;
    }
  }
  return nearest
    ? features.filter(
        (feature) =>
          feature.geometry.type === "Point" &&
          feature.geometry.coordinates[0] === nearest[0] &&
          feature.geometry.coordinates[1] === nearest[1],
      )
    : [];
}
