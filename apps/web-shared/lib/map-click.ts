import type {
  Map as MapLibreMap,
  MapGeoJSONFeature,
  PointLike,
} from "maplibre-gl";
import { MAP_LAYERS, MAP_LAYER_KINDS, POINT_LAYER_KINDS } from "./map-catalog";
import {
  communityInspection,
  communityLayerIds,
  isCommunityLayer,
} from "./map-community";
import { isMobilityLayer, mobilityInspection } from "./map-mobility";
import { isParcelLayer, parcelLockerInspection } from "./map-parcel-lockers";
import type { OverlayInspection } from "./map-overlays";
import {
  closestPointFeatures,
  groupedPointInspection,
} from "./map-point-presentation";
import { propertyFeatureInspection } from "./map-property-layers";
import { tariffAreaInspection } from "./map-tariff-areas";
import {
  isWaterArrearsLayer,
  waterArrearsInspection,
} from "./map-water-arrears";
import { SUMMARY_KINDS, summaryLayerId } from "./map-vector-summaries";

type ScreenPoint = { x: number; y: number };
export type LayerInspections = Partial<Record<string, OverlayInspection>>;
const MAX_ITEMS = 6;

const around = (point: ScreenPoint, radius: number): [PointLike, PointLike] => [
  [point.x - radius, point.y - radius],
  [point.x + radius, point.y + radius],
];

function screenDistance(
  map: MapLibreMap,
  feature: MapGeoJSONFeature,
  point: ScreenPoint,
) {
  if (feature.geometry.type !== "Point") return Infinity;
  const projected = map.project(
    feature.geometry.coordinates as [number, number],
  );
  return Math.hypot(projected.x - point.x, projected.y - point.y);
}

const nearest = (
  map: MapLibreMap,
  features: MapGeoJSONFeature[],
  point: ScreenPoint,
) =>
  features.toSorted(
    (a, b) => screenDistance(map, a, point) - screenDistance(map, b, point),
  )[0];

/**
 * Features under a click on the enabled layers. Point markers win; lines,
 * civic areas and tariff areas are only consulted when no marker was hit.
 */
export function clickedFeatures(
  map: MapLibreMap,
  point: ScreenPoint,
  active: Partial<Record<string, boolean>>,
) {
  const existing = (ids: string[]) => ids.filter((id) => !!map.getLayer(id));
  const query = (where: PointLike | [PointLike, PointLike], ids: string[]) =>
    map.queryRenderedFeatures(where, { layers: ids });
  const pointLayers = existing(
    POINT_LAYER_KINDS.filter(
      (kind) => active[kind] && kind !== "heatTariffs",
    ).flatMap((kind) => [
      kind,
      `${kind}-vector-point`,
      `${kind}-stops`,
      `${kind}-stop-icons`,
      `${kind}-clusters`,
    ]),
  );
  const points = closestPointFeatures(
    pointLayers.length ? query(around(point, 6), pointLayers) : [],
    point,
    (coordinates) => map.project(coordinates),
  );
  // Polygons inspect the exact cursor location. A directly clicked
  // cadastral object at detail zoom retains its existing priority.
  const cadastreHits = existing([
    "cadastre-building-hit",
    "cadastre-parcel-hit",
  ]);
  const propertyUnderCursor =
    map.getZoom() >= 13 &&
    cadastreHits.length > 0 &&
    query([point.x, point.y], cadastreHits).length > 0;
  if (
    !points.length &&
    active.publicTransport &&
    map.getLayer("publicTransport")
  )
    points.push(...query(around(point, 3), ["publicTransport"]));
  if (!points.length) {
    const civicLines = existing(
      ["cycling", "regionalBuses", "trains"]
        .filter((kind) => active[kind])
        .flatMap(communityLayerIds),
    );
    if (civicLines.length) points.push(...query(around(point, 3), civicLines));
  }
  if (!points.length) {
    const civicAreas = existing(
      [
        "buildingEnergy",
        "shelters",
        ...(!propertyUnderCursor ? ["populationDensity"] : []),
      ].filter((kind) => active[kind]),
    );
    if (civicAreas.length)
      points.push(...query([point.x, point.y], civicAreas));
  }
  if (
    !points.length &&
    !propertyUnderCursor &&
    active.heatTariffs &&
    map.getLayer("heatTariffs")
  ) {
    const area = query([point.x, point.y], ["heatTariffs"])[0];
    if (area) points.push(area);
  }
  const summaryLayers = existing(
    SUMMARY_KINDS.filter((kind) => active[kind]).map(summaryLayerId),
  );
  const summaries = summaryLayers.length
    ? query(around(point, 6), summaryLayers)
    : [];
  return { points, summaries };
}

/** The clicked group marker nearest the cursor, to expand by zooming in. */
export function clickedAggregate(
  map: MapLibreMap,
  features: MapGeoJSONFeature[],
  point: ScreenPoint,
) {
  // Only expand a dot the user actually clicked, not a nearby invisible cell.
  return nearest(
    map,
    features.filter(
      (feature) =>
        (feature.properties?.cluster || feature.properties?.aggregate) &&
        feature.geometry.type === "Point",
    ),
    point,
  );
}

/**
 * A small polygon's visible marker may be many metres from the cursor at
 * country scale. Inspect its exact interior source anchor instead.
 */
export function summaryAnchor(
  map: MapLibreMap,
  summaries: MapGeoJSONFeature[],
  kind: string,
  point: ScreenPoint,
): [number, number] | null {
  const hit = nearest(
    map,
    summaries.filter((feature) => feature.properties.kind === kind),
    point,
  );
  const lng = Number(hit?.properties.source_lng);
  const lat = Number(hit?.properties.source_lat);
  return Number.isFinite(lng) && Number.isFinite(lat) ? [lng, lat] : null;
}

/** Group clicked markers by layer; transit keeps every coincident stop. */
export function pointInspections(features: MapGeoJSONFeature[]) {
  const results: LayerInspections = {};
  for (const feature of features) {
    const kind = String(feature.properties.kind ?? feature.layer.id);
    const p = feature.properties;
    const result = isCommunityLayer(kind)
      ? communityInspection(p)
      : isMobilityLayer(kind)
        ? mobilityInspection(p)
        : isParcelLayer(kind)
          ? parcelLockerInspection(p)
          : kind === "heatTariffs"
            ? tariffAreaInspection(p)
            : isWaterArrearsLayer(kind)
              ? waterArrearsInspection(p)
              : (groupedPointInspection(p) ?? propertyFeatureInspection(p));
    const previous = results[kind] ?? { items: [], limited: false };
    if (!previous.items.some((item) => item.id === result.items[0].id)) {
      if (kind === "publicTransport" || previous.items.length < MAX_ITEMS)
        previous.items.push(...result.items);
      else previous.limited = true;
    }
    results[kind] = previous;
  }
  return results;
}

/** Forest stands drawn from the local vector snapshot, one item per stand. */
export function forestStandInspection(
  features: MapGeoJSONFeature[],
): OverlayInspection {
  const unique = [
    ...new Map(
      features.map((feature) => [feature.properties.source_id, feature]),
    ).values(),
  ];
  return {
    items: unique.slice(0, MAX_ITEMS).map((feature) => {
      const p = feature.properties;
      const overview = p.overview === true;
      const facts = overview
        ? [{ label: "Attēlojums", value: "Apvienotas kategoriju teritorijas" }]
        : [{ label: "Nogabala ID", value: String(p.source_id) }];
      if (p.category)
        facts.push({ label: "Zemes kategorija", value: String(p.category) });
      if (Number(p.inventory_year) >= 1900)
        facts.push({
          label: "Inventarizācijas gads",
          value: String(p.inventory_year),
        });
      if (Number(p.age_at_inventory) > 0)
        facts.push({
          label: "Vecums inventarizācijā",
          value: `${p.age_at_inventory} gadi`,
        });
      return {
        id: String(p.source_id),
        title: overview
          ? "Meža zemju pārskats"
          : "Meža inventarizācijas nogabals",
        facts,
      };
    }),
    limited: unique.length > MAX_ITEMS,
  };
}

/** Raster layers that answer a point query at the current zoom. */
export function inspectableLayers(
  active: Partial<Record<string, boolean>>,
  zoom: number,
) {
  return MAP_LAYER_KINDS.filter(
    (kind) =>
      active[kind] &&
      MAP_LAYERS[kind].type !== "geojson" &&
      MAP_LAYERS[kind].inspectable !== false &&
      zoom >= MAP_LAYERS[kind].minzoom,
  );
}
