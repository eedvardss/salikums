import type {
  ExpressionSpecification,
  GeoJSONSource,
  Map as MapLibreMap,
} from "maplibre-gl";
import { firstLabelLayerId } from "./map-basemap";
import {
  createMapSnapshotCache,
  createSnapshotPublisher,
} from "./map-snapshots";

export type PriceKind = "apartment" | "land" | "house";
export type PriceData = GeoJSON.FeatureCollection<GeoJSON.Polygon> & {
  metadata: {
    kind: PriceKind;
    cellSizeM: number;
    saleCount: number;
    fromDate: string;
    toDate: string;
    generatedAt: string;
    source: { url: string; modifiedAt: string };
  };
};
/** One kind's cells by grid size in metres. */
type PriceBundle = Record<string, PriceData>;

export const PRICE_KINDS: Record<PriceKind, string> = {
  apartment: "Dzīvokļi",
  land: "Zeme",
  house: "Mājas",
};
/** Upper bounds of the first four colours, €/m². */
export const PRICE_BREAKS: Record<PriceKind, number[]> = {
  apartment: [250, 750, 1500, 2500],
  land: [2, 10, 30, 70],
  house: [250, 750, 1250, 2000],
};
export const PRICE_COLORS = [
  "#edf0be",
  "#b3d59b",
  "#60ad9b",
  "#367e96",
  "#354b7d",
];
/** Every zoom shows the same 1 km cells; the bundle's coarser grids are unused. */
const CELL_SIZE_M = 1000;
const BUNDLED_CELL_SIZES_M = [1000, 5000, 20000];
export const CELL_SIZE_TEXT = `${CELL_SIZE_M / 1000} × ${CELL_SIZE_M / 1000} km`;

export const formatWhole = (value: number) =>
  value.toLocaleString("lv-LV", { maximumFractionDigits: 0 });

export const isPriceKind = (value: string): value is PriceKind =>
  Object.hasOwn(PRICE_KINDS, value);

const snapshots = createMapSnapshotCache<PriceBundle>(async (url) => {
  const response = await fetch(url, { signal: AbortSignal.timeout(30000) });
  if (!response.ok) throw new Error("Price snapshot unavailable");
  const bundle = (await response.json()) as PriceBundle;
  for (const size of BUNDLED_CELL_SIZES_M) {
    if (
      bundle[size]?.type !== "FeatureCollection" ||
      !Array.isArray(bundle[size]?.features)
    )
      throw new Error("Invalid price snapshot");
  }
  return bundle;
});
const snapshotUrl = (kind: PriceKind) => `/api/v1/map/prices/${kind}.json`;

export const cachedPrices = (kind: PriceKind) =>
  snapshots.peek(snapshotUrl(kind))?.[CELL_SIZE_M];
export const loadPrices = async (kind: PriceKind) =>
  (await snapshots.load(snapshotUrl(kind)))[CELL_SIZE_M];

export const PRICE_LAYER = "sale-price-cells";
const PRICE_LAYERS = [PRICE_LAYER, `${PRICE_LAYER}-border`];
const publishPrices = createSnapshotPublisher<GeoJSON.FeatureCollection>();

function priceFillColor(kind: PriceKind): ExpressionSpecification {
  const [lowest, ...colors] = PRICE_COLORS;
  return [
    "step",
    ["get", "median"],
    lowest,
    ...PRICE_BREAKS[kind].flatMap((bound, index) => [bound, colors[index]]),
  ] as unknown as ExpressionSpecification;
}

function installPriceLayers(map: MapLibreMap, kind: PriceKind) {
  map.addSource(PRICE_LAYER, {
    type: "geojson",
    data: { type: "FeatureCollection", features: [] },
    attribution: '<a href="https://data.gov.lv">VZD darījumi</a> · CC BY 4.0',
  });
  const firstLabel = firstLabelLayerId(map);
  map.addLayer(
    {
      id: PRICE_LAYER,
      type: "fill",
      source: PRICE_LAYER,
      paint: { "fill-color": priceFillColor(kind), "fill-opacity": 0.66 },
    },
    firstLabel,
  );
  map.addLayer(
    {
      id: `${PRICE_LAYER}-border`,
      type: "line",
      source: PRICE_LAYER,
      paint: {
        "line-color": "#ffffff",
        "line-width": 0.7,
        "line-opacity": 0.5,
      },
    },
    firstLabel,
  );
}

/** Draw the cells, coloured by the breaks of the kind they belong to. */
export function showPrices(
  map: MapLibreMap,
  data: PriceData,
  visible: boolean,
) {
  const { kind } = data.metadata;
  if (!map.getSource(PRICE_LAYER)) installPriceLayers(map, kind);
  publishPrices(map.getSource(PRICE_LAYER) as GeoJSONSource, data);
  map.setPaintProperty(PRICE_LAYER, "fill-color", priceFillColor(kind));
  for (const id of PRICE_LAYERS)
    map.setLayoutProperty(id, "visibility", visible ? "visible" : "none");
}

export function removePrices(map: MapLibreMap) {
  for (const id of PRICE_LAYERS) if (map.getLayer(id)) map.removeLayer(id);
  if (map.getSource(PRICE_LAYER)) map.removeSource(PRICE_LAYER);
}
