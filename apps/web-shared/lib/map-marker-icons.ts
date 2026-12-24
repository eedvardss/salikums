import type { Map, SymbolLayerSpecification } from "maplibre-gl";

type MarkerPath = {
  d: string;
  fill: string;
  stroke?: string;
  strokeWidth?: number;
  halo?: boolean;
};
type Marker = { color: string; paths: MarkerPath[] };

/** Shared artwork for the layer picker and map; no external sprite requests. */
export const MAP_MARKER_ICONS: Record<
  | "evCharging"
  | "fuelStations"
  | "publicTransport"
  | "regionalBuses"
  | "trains"
  | "shelters",
  Marker
> = {
  regionalBuses: {
    color: "#b87c29",
    paths: [
      {
        d: "M7 3h10a3 3 0 0 1 3 3v12H4V6a3 3 0 0 1 3-3zM6 18v3m12-3v3",
        fill: "#b87c29",
        stroke: "#80501a",
        strokeWidth: 1.4,
        halo: true,
      },
      { d: "M6.5 6h11v6h-11zM7 15h2v2H7zM15 15h2v2h-2z", fill: "#fff" },
    ],
  },
  trains: {
    color: "#7856ab",
    paths: [
      {
        d: "M7 2h10a3 3 0 0 1 3 3v10a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3V5a3 3 0 0 1 3-3zM8 18l-3 4m11-4 3 4M7 20h10",
        fill: "#7856ab",
        stroke: "#523875",
        strokeWidth: 1.3,
        halo: true,
      },
      { d: "M7 5h10v6H7zM7 14h2v2H7zM15 14h2v2h-2z", fill: "#fff" },
    ],
  },
  shelters: {
    color: "#327cb6",
    paths: [
      {
        d: "M12 2 2 8v6c0 5 6 8 10 10 4-2 10-5 10-10V8z",
        fill: "#327cb6",
        stroke: "#23547b",
        strokeWidth: 1.3,
        halo: true,
      },
      { d: "m12 6 7 11H5z", fill: "#fff" },
    ],
  },
  evCharging: {
    color: "#f3c52c",
    paths: [
      {
        d: "M13.5 2 4 13h6l-1 9L20 9h-7z",
        fill: "#f3c52c",
        stroke: "#a06b0a",
        strokeWidth: 1.2,
        halo: true,
      },
    ],
  },
  fuelStations: {
    color: "#df742b",
    paths: [
      {
        d: "M14 12h2a2 2 0 0 1 2 2v3a2 2 0 0 0 4 0V9l-4-4",
        fill: "none",
        stroke: "#b95c20",
        strokeWidth: 2.4,
        halo: true,
      },
      {
        d: "M4 21V5a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v16zM3 21h12",
        fill: "#df742b",
        stroke: "#a6501c",
        strokeWidth: 1.2,
        halo: true,
      },
      { d: "M6 5h6v5H6z", fill: "#fff" },
    ],
  },
  publicTransport: {
    color: "#347fc4",
    paths: [
      {
        d: "M6 18v3m12-3v3",
        fill: "none",
        stroke: "#255b8d",
        strokeWidth: 2.6,
        halo: true,
      },
      {
        d: "M7 3h10a3 3 0 0 1 3 3v11a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a3 3 0 0 1 3-3z",
        fill: "#347fc4",
        stroke: "#255b8d",
        strokeWidth: 1.2,
        halo: true,
      },
      { d: "M6.5 6h11v6h-11z", fill: "#fff" },
      {
        d: "M7 16h1m8 0h1",
        fill: "none",
        stroke: "#fff",
        strokeWidth: 1.8,
      },
    ],
  },
};

export type MapMarkerKind = keyof typeof MAP_MARKER_ICONS;

export function hasMapMarkerIcon(kind: string): kind is MapMarkerKind {
  return Object.hasOwn(MAP_MARKER_ICONS, kind);
}

/** Rasterize tiny, crisp sprites once per style, not once per feature. */
export function registerMapMarkerIcons(map: Map) {
  const ratio = 3;
  const size = 24 * ratio;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext("2d")!;
  ctx.scale(ratio, ratio);
  ctx.lineCap = ctx.lineJoin = "round";

  for (const [kind, marker] of Object.entries(MAP_MARKER_ICONS)) {
    const id = `salikums-${kind}`;
    if (map.hasImage(id)) continue;
    ctx.clearRect(0, 0, 24, 24);
    const paths = marker.paths.map((style) => ({
      ...style,
      path: new Path2D(style.d),
    }));
    // Outline the silhouette, leaving the map visible around the icon.
    for (const item of paths) {
      if (!item.halo) continue;
      ctx.strokeStyle = "#fff";
      ctx.lineWidth = (item.strokeWidth ?? 0) + 3;
      ctx.stroke(item.path);
    }
    for (const item of paths) {
      if (item.fill !== "none") {
        ctx.fillStyle = item.fill;
        ctx.fill(item.path);
      }
      if (item.stroke) {
        ctx.strokeStyle = item.stroke;
        ctx.lineWidth = item.strokeWidth ?? 1;
        ctx.stroke(item.path);
      }
    }
    map.addImage(id, ctx.getImageData(0, 0, size, size), { pixelRatio: ratio });
  }
}

export function installMapMarkerLayer(
  map: Map,
  kind: MapMarkerKind,
  options: { id?: string; minzoom?: number } = {},
) {
  const layer: SymbolLayerSpecification = {
    id: options.id ?? kind,
    type: "symbol",
    source: kind,
    minzoom: options.minzoom ?? 0,
    filter: ["==", ["geometry-type"], "Point"],
    layout: {
      visibility: "none",
      "icon-image": `salikums-${kind}`,
      "icon-size":
        kind === "regionalBuses"
          ? [
              "interpolate",
              ["linear"],
              ["zoom"],
              5,
              0.1,
              8,
              0.2,
              12,
              0.6,
              17,
              0.75,
            ]
          : kind === "trains"
            ? ["interpolate", ["linear"], ["zoom"], 5, 0.23, 12, 0.65, 17, 0.75]
            : ["interpolate", ["linear"], ["zoom"], 5, 0.55, 12, 0.7, 17, 0.75],
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
      "icon-padding": 0,
      "icon-pitch-alignment": "viewport",
      "icon-rotation-alignment": "viewport",
    },
  };
  map.addLayer(layer);
}
