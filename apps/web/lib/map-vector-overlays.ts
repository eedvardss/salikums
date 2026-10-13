import type {
  ExpressionSpecification,
  LayerSpecification,
  Map as MapLibreMap,
  VectorTileSource,
} from "maplibre-gl";
import {
  GEORIGA_KINDS,
  GEORIGA_MANIFEST,
  georigaStyle,
  isGeorigaLayer,
} from "./map-georiga.ts";
import { PLANNING_PALETTES } from "./map-planning-colors.ts";

export const VECTOR_MANIFESTS = [
  {
    url: "/api/v1/map/property-points/manifest",
    kinds: [
      "newBuildings",
      "reconstruction",
      "demolition",
      "apartmentTransactions",
      "landTransactions",
      "houseTransactions",
    ],
  },
  {
    url: "/api/v1/map/planning/vector/manifest",
    kinds: [
      "zoning",
      "restrictions",
      "specialConditions",
      "riskZones",
      "localPlans",
      "detailedPlans",
    ],
  },
  {
    url: "/api/v1/map/nature/vector/manifest",
    kinds: ["protectedAreas", "natureMonuments", "notableTrees"],
  },
  {
    url: "/api/v1/map/environment/vector/manifest",
    kinds: ["pollutionHistorical", "degradedBuildings"],
  },
  {
    url: "/api/v1/map/context-vector/manifest",
    kinds: [
      "floodSea",
      "floodSpring",
      "floodIce",
      "noiseRiga",
      "noiseRigaNight",
      "noiseRail",
      "noiseAirport",
      "forestStands",
    ],
  },
  { url: GEORIGA_MANIFEST, kinds: GEORIGA_KINDS as string[] },
];

export type VectorLayer = {
  id: string;
  sourceLayer: string;
  tiles: string[];
  minzoom: number;
  maxzoom: number;
  bounds: [number, number, number, number];
  attribution?: string;
  geometryType?: string;
  sourceUrl?: string;
  /** Optional provenance carried by local snapshot manifests (GEO RĪGA). */
  featureCount?: number;
  legend?: [string, string][];
  sources?: {
    title?: string;
    packageUrl?: string;
    publishedAt?: string;
    fetchedAt?: string;
  }[];
  importedAt?: string;
};

/** Only a complete, local snapshot can replace the official raster fallback. */
export function vectorLayers(
  raw: unknown,
  allowed: readonly string[],
): VectorLayer[] {
  if (!raw || typeof raw !== "object") return [];
  const manifest = raw as Record<string, unknown>;
  const entries = Array.isArray(manifest.layers)
    ? manifest.layers
    : manifest.layers && typeof manifest.layers === "object"
      ? Object.entries(manifest.layers).map(([id, value]) => ({
          id,
          ...(value as object),
        }))
      : [];
  return entries.flatMap((entry) => {
    if (!entry || typeof entry !== "object") return [];
    const layer = { ...manifest, ...entry };
    const id = layer.id ?? layer.kind ?? layer.sourceLayer;
    if (
      typeof id !== "string" ||
      !allowed.includes(id) ||
      layer.complete !== true ||
      layer.available !== true
    )
      return [];
    if (
      !Array.isArray(layer.tiles) ||
      !layer.tiles.length ||
      !layer.tiles.every(
        (url: unknown) =>
          typeof url === "string" &&
          url.startsWith("/api/v1/map/") &&
          url.includes("{z}/{x}/{y}"),
      )
    )
      return [];
    const minzoom = layer.minzoom,
      maxzoom = layer.maxzoom;
    if (
      !Number.isInteger(minzoom) ||
      !Number.isInteger(maxzoom) ||
      minzoom < 0 ||
      maxzoom > 22 ||
      minzoom > maxzoom
    )
      return [];
    const bounds = layer.bounds;
    if (
      !Array.isArray(bounds) ||
      bounds.length !== 4 ||
      !bounds.every(Number.isFinite) ||
      bounds[0] >= bounds[2] ||
      bounds[1] >= bounds[3]
    )
      return [];
    return [
      {
        id,
        sourceLayer:
          typeof layer.sourceLayer === "string" ? layer.sourceLayer : id,
        tiles: layer.tiles,
        minzoom,
        maxzoom,
        bounds,
        attribution: layer.attribution,
        geometryType: layer.geometryType,
        sourceUrl: layer.sourceUrl ?? layer.sourceURL ?? layer.catalogURL,
        ...provenance(layer),
      } as VectorLayer,
    ];
  });
}

/** Bounded, typed provenance fields; anything malformed is dropped. */
function provenance(layer: Record<string, unknown>): Partial<VectorLayer> {
  const text = (value: unknown, limit = 200) =>
    typeof value === "string" ? value.slice(0, limit) : undefined;
  const result: Partial<VectorLayer> = {};
  if (Number.isInteger(layer.featureCount))
    result.featureCount = layer.featureCount as number;
  if (Array.isArray(layer.legend))
    result.legend = layer.legend
      .filter(
        (entry): entry is [string, string] =>
          Array.isArray(entry) &&
          typeof entry[0] === "string" &&
          typeof entry[1] === "string" &&
          /^#[0-9a-fA-F]{6}$/.test(entry[1]),
      )
      .slice(0, 16)
      .map(([label, color]) => [label.slice(0, 120), color]);
  if (Array.isArray(layer.sources))
    result.sources = layer.sources.slice(0, 8).map((entry) => {
      const source = (entry ?? {}) as Record<string, unknown>;
      return {
        title: text(source.title),
        packageUrl: text(source.packageUrl)?.startsWith("https://data.gov.lv/")
          ? text(source.packageUrl)
          : undefined,
        publishedAt: text(source.publishedAt, 40),
        fetchedAt: text(source.fetchedAt, 40),
      };
    });
  const imported = text(layer.importedAt, 40);
  if (imported) result.importedAt = imported;
  return result;
}

export const vectorLayerIds = (kind: string) =>
  ["fill", "line", "point"].map((part) => `${kind}-vector-${part}`);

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

export function installVectorLayers(
  map: MapLibreMap,
  layers: VectorLayer[],
  active: Partial<Record<string, boolean>>,
  sourcePrefix: string,
  retry = false,
  onFailure?: (kind: string, error: unknown) => void,
): string[] {
  const sources = new Map<string, string>();
  const groups = new Map<string, string[]>();
  const sourceKey = (layer: VectorLayer) =>
    JSON.stringify([layer.tiles, layer.minzoom, layer.maxzoom, layer.bounds]);
  for (const layer of layers) {
    const key = sourceKey(layer);
    groups.set(key, [...(groups.get(key) ?? []), layer.id]);
  }
  const installed: string[] = [];
  for (const layer of layers) {
    try {
      const key = sourceKey(layer);
      let source = sources.get(key);
      if (!source) {
        source = `${sourcePrefix}-${groups.get(key)!.toSorted().join("-")}`;
        const config = {
          type: "vector" as const,
          tiles: layer.tiles,
          minzoom: layer.minzoom,
          maxzoom: layer.maxzoom,
          bounds: layer.bounds,
          attribution: [
            ...new Set(
              layers
                .filter((item) => sourceKey(item) === key)
                .map((item) => item.attribution)
                .filter(Boolean),
            ),
          ]
            .toSorted()
            .join(" | "),
        };
        let existing = map.getSource(source) as VectorTileSource | undefined;
        const stored = existing?.serialize();
        if (
          stored &&
          (stored.minzoom !== config.minzoom ||
            stored.maxzoom !== config.maxzoom ||
            JSON.stringify(stored.bounds) !== JSON.stringify(config.bounds) ||
            stored.attribution !== config.attribution)
        ) {
          // Coverage and attribution can change between official snapshots too.
          // setTiles alone would silently retain an older source's bounds.
          for (const style of map.getStyle().layers ?? [])
            if ("source" in style && style.source === source)
              map.removeLayer(style.id);
          map.removeSource(source);
          existing = undefined;
        }
        if (!existing) {
          map.addSource(source, config);
          if (!map.getSource(source))
            throw new Error(`Map source ${source} was not installed`);
        } else if (
          retry ||
          JSON.stringify(existing.serialize().tiles) !==
            JSON.stringify(layer.tiles)
        )
          existing.setTiles(layer.tiles);
        sources.set(key, source);
      }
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
          visibility: active[kind] ? ("visible" as const) : ("none" as const),
        },
      };
      const riga = isGeorigaLayer(kind) ? georigaStyle(kind) : null;
      const styles: LayerSpecification[] = [
        {
          ...common,
          id: `${kind}-vector-fill`,
          type: "fill",
          filter: ["==", ["geometry-type"], "Polygon"],
          paint: {
            "fill-color": color,
            "fill-opacity": riga
              ? riga.fillOpacity
              : kind === "zoning"
                ? 0.66
                : kind.startsWith("noise")
                  ? 0.5
                  : kind === "forestStands"
                    ? 0.27
                    : 0.22,
          },
        },
        {
          ...common,
          id: `${kind}-vector-line`,
          type: "line",
          // At country scale these boundaries occupy less than a pixel. Keep
          // area coverage visible without building a second bucket of every edge.
          minzoom: Math.max(
            layer.minzoom,
            kind === "forestStands" ? 12 : kind === "zoning" ? 11 : 4,
          ),
          filter: [
            "all",
            ["!=", ["geometry-type"], "Point"],
            ["!=", ["get", "subdivided"], true],
          ],
          paint: {
            "line-color": color,
            "line-width": riga
              ? [
                  "interpolate",
                  ["linear"],
                  ["zoom"],
                  10,
                  [
                    "case",
                    ["==", ["geometry-type"], "Polygon"],
                    riga.lineWidth[0][1],
                    riga.lineWidth[0][0],
                  ],
                  16,
                  [
                    "case",
                    ["==", ["geometry-type"], "Polygon"],
                    riga.lineWidth[1][1],
                    riga.lineWidth[1][0],
                  ],
                ]
              : [
                  "interpolate",
                  ["linear"],
                  ["zoom"],
                  4,
                  0.25,
                  10,
                  0.65,
                  16,
                  kind === "degradedBuildings" ? 1.6 : 1.1,
                ],
            "line-opacity": riga
              ? riga.lineOpacity
              : kind === "zoning" || kind.startsWith("noise")
                ? 0.45
                : 0.85,
          },
        },
        {
          ...common,
          id: `${kind}-vector-point`,
          type: "circle",
          filter: ["==", ["geometry-type"], "Point"],
          paint: {
            "circle-color": color,
            "circle-radius": riga
              ? [
                  "interpolate",
                  ["linear"],
                  ["zoom"],
                  10,
                  riga.radius[0],
                  16,
                  riga.radius[1],
                ]
              : ["interpolate", ["linear"], ["zoom"], 4, 0.9, 9, 1.6, 15, 3.4],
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
      for (const style of styles) {
        const existing = map.getLayer(style.id);
        if (
          existing &&
          "source" in existing &&
          (existing.source !== source ||
            existing.sourceLayer !== layer.sourceLayer)
        )
          map.removeLayer(style.id);
        if (!map.getLayer(style.id))
          map.addLayer(
            style,
            map.getLayer("building-3d") ? "building-3d" : "parcels",
          );
        if (!map.getLayer(style.id))
          throw new Error(`Map layer ${style.id} was not installed`);
        map.setLayoutProperty(
          style.id,
          "visibility",
          active[kind] ? "visible" : "none",
        );
      }
      // Source and display layers exist before hiding their raster equivalents.
      if (map.getLayer(kind)) map.setLayoutProperty(kind, "visibility", "none");
      installed.push(kind);
    } catch (error) {
      // MapLibre can reject one source/style while independent siblings work.
      // Keep that kind's raster fallback and remove only its partial vector set.
      for (const id of vectorLayerIds(layer.id))
        if (map.getLayer(id)) map.removeLayer(id);
      onFailure?.(layer.id, error);
    }
  }
  // Repeated bundled↔partitioned manifests must not retain unused source caches.
  // Only touch this manifest's namespace; other overlays and base maps are peers.
  if (map.getStyle) {
    const wanted = new Set(installed.flatMap(vectorLayerIds));
    for (const style of map.getStyle().layers ?? [])
      if (
        "source" in style &&
        typeof style.source === "string" &&
        style.source.startsWith(`${sourcePrefix}-`) &&
        !wanted.has(style.id)
      )
        map.removeLayer(style.id);
    const style = map.getStyle();
    const used = new Set(
      (style.layers ?? []).flatMap((layer) =>
        "source" in layer ? [layer.source] : [],
      ),
    );
    for (const id of Object.keys(style.sources ?? {}))
      if (id.startsWith(`${sourcePrefix}-`) && !used.has(id))
        map.removeSource(id);
  }
  return installed;
}
