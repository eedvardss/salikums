import type {
  CircleLayerSpecification,
  ExpressionSpecification,
  FillLayerSpecification,
  LayerSpecification,
  LineLayerSpecification,
} from "maplibre-gl";
import { georigaStyle, isGeorigaLayer } from "./map-georiga.ts";
import { PLANNING_PALETTES } from "./map-planning-colors.ts";
import type { VectorLayer } from "./map-vector-overlays.ts";

export const VECTOR_COLORS: Record<string, string> = {
  newBuildings: "#426d78",
  reconstruction: "#547b71",
  demolition: "#94655f",
  apartmentTransactions: "#6e657e",
  landTransactions: "#216958",
  houseTransactions: "#61766b",
  zoning: "#ad8145",
  restrictions: "#a86236",
  specialConditions: "#6e61a3",
  riskZones: "#b33f61",
  localPlans: "#6d5793",
  detailedPlans: "#176f83",
  protectedAreas: "#398160",
  natureMonuments: "#3e7d51",
  notableTrees: "#2a734f",
  floodSea: "#237fb3",
  floodSpring: "#2475ab",
  floodIce: "#556fa9",
  forestStands: "#528058",
  pollutionHistorical: "#b42318",
  degradedBuildings: "#ac2323",
};

type GeorigaStyle = ReturnType<typeof georigaStyle>;
type LineWidth = NonNullable<LineLayerSpecification["paint"]>["line-width"];
type CircleRadius = NonNullable<
  CircleLayerSpecification["paint"]
>["circle-radius"];

function fillOpacity(
  kind: string,
): NonNullable<FillLayerSpecification["paint"]>["fill-opacity"] {
  if (isGeorigaLayer(kind)) return georigaStyle(kind).fillOpacity;
  if (kind === "zoning") return 0.66;
  if (kind.startsWith("noise")) return 0.5;
  if (kind === "forestStands") return 0.27;
  return 0.22;
}

/** GEO RĪGA draws standalone lines wider than polygon outlines. */
function georigaLineWidth({ lineWidth }: GeorigaStyle): LineWidth {
  const [far, near] = lineWidth.map(([line, outline]) => [
    "case",
    ["==", ["geometry-type"], "Polygon"],
    outline,
    line,
  ]) as ExpressionSpecification[];
  return ["interpolate", ["linear"], ["zoom"], 10, far, 16, near];
}

function lineWidth(kind: string): LineWidth {
  if (isGeorigaLayer(kind)) return georigaLineWidth(georigaStyle(kind));
  return [
    "interpolate",
    ["linear"],
    ["zoom"],
    4,
    0.25,
    10,
    0.65,
    16,
    kind === "degradedBuildings" ? 1.6 : 1.1,
  ];
}

function lineOpacity(kind: string) {
  if (isGeorigaLayer(kind)) return georigaStyle(kind).lineOpacity;
  return kind === "zoning" || kind.startsWith("noise") ? 0.45 : 0.85;
}

/**
 * At country scale these boundaries occupy less than a pixel. Keep
 * area coverage visible without building a second bucket of every edge.
 */
function lineMinZoom(kind: string) {
  if (kind === "forestStands") return 12;
  if (kind === "zoning") return 11;
  return 4;
}

function pointRadius(kind: string): CircleRadius {
  if (isGeorigaLayer(kind)) {
    const [far, near] = georigaStyle(kind).radius;
    return ["interpolate", ["linear"], ["zoom"], 10, far, 16, near];
  }
  return ["interpolate", ["linear"], ["zoom"], 4, 0.9, 9, 1.6, 15, 3.4];
}

/** The fill, line and point layers of one overlay, bottom first. */
export function vectorLayerStyles(
  layer: VectorLayer,
  source: string,
  visible: boolean,
): LayerSpecification[] {
  const kind = layer.id;
  const color: ExpressionSpecification = PLANNING_PALETTES[kind]
    ?.expression ?? [
    "coalesce",
    ["get", "color"],
    VECTOR_COLORS[kind] ?? "#88664c",
  ];
  const common = {
    source,
    "source-layer": layer.sourceLayer,
    minzoom: layer.minzoom,
    layout: {
      visibility: visible ? ("visible" as const) : ("none" as const),
    },
  };
  return [
    {
      ...common,
      id: `${kind}-vector-fill`,
      type: "fill",
      filter: ["==", ["geometry-type"], "Polygon"],
      paint: { "fill-color": color, "fill-opacity": fillOpacity(kind) },
    },
    {
      ...common,
      id: `${kind}-vector-line`,
      type: "line",
      minzoom: Math.max(layer.minzoom, lineMinZoom(kind)),
      filter: [
        "all",
        ["!=", ["geometry-type"], "Point"],
        ["!=", ["get", "subdivided"], true],
      ],
      paint: {
        "line-color": color,
        "line-width": lineWidth(kind),
        "line-opacity": lineOpacity(kind),
      },
    },
    {
      ...common,
      id: `${kind}-vector-point`,
      type: "circle",
      filter: ["==", ["geometry-type"], "Point"],
      paint: {
        "circle-color": color,
        "circle-radius": pointRadius(kind),
        "circle-opacity": 0.85,
        "circle-stroke-color": "#ffffff",
        "circle-stroke-width": [
          "interpolate",
          ["linear"],
          ["zoom"],
          4,
          0,
          10,
          0.3,
          15,
          0.7,
        ],
      },
    },
  ];
}
