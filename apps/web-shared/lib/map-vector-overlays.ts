import type { Map as MapLibreMap, VectorTileSource } from "maplibre-gl";
import { GEORIGA_KINDS, GEORIGA_MANIFEST } from "./map-georiga.ts";
import { vectorLayerStyles } from "./map-vector-styles.ts";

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

/** Layers cut from the same tiles share one source. */
const sourceKey = (layer: VectorLayer) =>
  JSON.stringify([layer.tiles, layer.minzoom, layer.maxzoom, layer.bounds]);

function vectorSource(sharing: VectorLayer[]) {
  const { tiles, minzoom, maxzoom, bounds } = sharing[0];
  const attributions = new Set(
    sharing.map((layer) => layer.attribution).filter(Boolean),
  );
  return {
    type: "vector" as const,
    tiles,
    minzoom,
    maxzoom,
    bounds,
    attribution: [...attributions].toSorted().join(" | "),
  };
}
type VectorSource = ReturnType<typeof vectorSource>;

function removeLayersOf(map: MapLibreMap, source: string) {
  for (const style of map.getStyle().layers ?? [])
    if ("source" in style && style.source === source) map.removeLayer(style.id);
}

/** Add the source, or bring an installed one up to date with its manifest. */
function installSource(
  map: MapLibreMap,
  id: string,
  config: VectorSource,
  retry: boolean,
) {
  let existing = map.getSource(id) as VectorTileSource | undefined;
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
    removeLayersOf(map, id);
    map.removeSource(id);
    existing = undefined;
  }
  if (!existing) {
    map.addSource(id, config);
    if (!map.getSource(id))
      throw new Error(`Map source ${id} was not installed`);
  } else if (
    retry ||
    JSON.stringify(existing.serialize().tiles) !== JSON.stringify(config.tiles)
  )
    existing.setTiles(config.tiles);
}

function installOverlayLayers(
  map: MapLibreMap,
  layer: VectorLayer,
  source: string,
  visible: boolean,
) {
  for (const style of vectorLayerStyles(layer, source, visible)) {
    const existing = map.getLayer(style.id);
    if (
      existing &&
      "source" in existing &&
      (existing.source !== source || existing.sourceLayer !== layer.sourceLayer)
    )
      map.removeLayer(style.id);
    if (!map.getLayer(style.id))
      map.addLayer(
        style,
        map.getLayer("building-3d") ? "building-3d" : "parcels",
      );
    if (!map.getLayer(style.id))
      throw new Error(`Map layer ${style.id} was not installed`);
    map.setLayoutProperty(style.id, "visibility", visible ? "visible" : "none");
  }
  // Source and display layers exist before hiding their raster equivalents.
  if (map.getLayer(layer.id))
    map.setLayoutProperty(layer.id, "visibility", "none");
}

/**
 * Repeated bundled↔partitioned manifests must not retain unused source caches.
 * Only touch this manifest's namespace; other overlays and base maps are peers.
 */
function removeStaleSources(
  map: MapLibreMap,
  sourcePrefix: string,
  installed: string[],
) {
  // Test doubles may leave the style out.
  if (!map.getStyle) return;
  const owned = (source: unknown) =>
    typeof source === "string" && source.startsWith(`${sourcePrefix}-`);
  const wanted = new Set(installed.flatMap(vectorLayerIds));
  for (const layer of map.getStyle().layers ?? [])
    if ("source" in layer && owned(layer.source) && !wanted.has(layer.id))
      map.removeLayer(layer.id);
  const style = map.getStyle();
  const used = new Set(
    (style.layers ?? []).flatMap((layer) =>
      "source" in layer ? [layer.source] : [],
    ),
  );
  for (const id of Object.keys(style.sources ?? {}))
    if (owned(id) && !used.has(id)) map.removeSource(id);
}

/**
 * Install one manifest's overlays, below the buildings and above the base map.
 * Returns the kinds that installed; the others keep their raster fallback.
 */
export function installVectorLayers(
  map: MapLibreMap,
  layers: VectorLayer[],
  active: Partial<Record<string, boolean>>,
  sourcePrefix: string,
  retry = false,
  onFailure?: (kind: string, error: unknown) => void,
): string[] {
  const layersByKey = new Map<string, VectorLayer[]>();
  for (const layer of layers) {
    const key = sourceKey(layer);
    layersByKey.set(key, [...(layersByKey.get(key) ?? []), layer]);
  }
  const sourceIds = new Map<string, string>();
  const installed: string[] = [];
  for (const layer of layers) {
    try {
      const key = sourceKey(layer);
      let source = sourceIds.get(key);
      if (!source) {
        const sharing = layersByKey.get(key)!;
        const kinds = sharing.map((item) => item.id).toSorted();
        source = `${sourcePrefix}-${kinds.join("-")}`;
        installSource(map, source, vectorSource(sharing), retry);
        sourceIds.set(key, source);
      }
      installOverlayLayers(map, layer, source, !!active[layer.id]);
      installed.push(layer.id);
    } catch (error) {
      // MapLibre can reject one source/style while independent siblings work.
      // Keep that kind's raster fallback and remove only its partial vector set.
      for (const id of vectorLayerIds(layer.id))
        if (map.getLayer(id)) map.removeLayer(id);
      onFailure?.(layer.id, error);
    }
  }
  removeStaleSources(map, sourcePrefix, installed);
  return installed;
}
