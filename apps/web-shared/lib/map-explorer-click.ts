import type { MapGeoJSONFeature, MapMouseEvent } from "maplibre-gl";
import {
  clickedAggregate,
  clickedFeatures,
  inspectableLayers,
} from "./map-click";
import { clusterZoomTarget } from "./map-cluster-zoom";
import { PRICE_LAYER } from "./map-prices";

/** From this zoom a click on the map opens the place analysis. */
const PLACE_ZOOM = 13;

export type ExplorerClickState = {
  walkOpen: boolean;
  measuring: boolean;
  parcels: boolean;
  buildings: boolean;
  overlays: Partial<Record<string, boolean>>;
};

export type ExplorerClickActions = {
  /** Measuring takes the click. */
  measure: (event: MapMouseEvent) => void;
  /** Forget what the last click showed. */
  reset: () => void;
  /** The click hit markers, so no place analysis. */
  closePlace: () => void;
  /** Open the place analysis at the clicked point. */
  openPlace: (place: { lng: number; lat: number }) => void;
  /** Look up the clicked markers and these raster layers. */
  inspect: (
    rasterKinds: string[],
    clicked: { points: MapGeoJSONFeature[]; summaries: MapGeoJSONFeature[] },
  ) => void;
};

/**
 * What a click on the explorer map does, in order: the 15-minute view and
 * measuring take it; the price map shows its popup; a cluster dot zooms in;
 * otherwise the click opens the place analysis and inspects the layers.
 */
export function routeExplorerClick(
  event: MapMouseEvent,
  state: ExplorerClickState,
  actions: ExplorerClickActions,
) {
  const m = event.target;
  // The price map's own click handler shows its popup unless told to skip.
  const skipPriceMap = () => {
    (
      event.originalEvent as MouseEvent & { priceMapSkip?: boolean }
    ).priceMapSkip = true;
  };
  if (state.walkOpen) return skipPriceMap();
  if (state.measuring) {
    skipPriceMap();
    return actions.measure(event);
  }
  if (state.parcels || state.buildings) skipPriceMap();
  else if (
    m.getLayer(PRICE_LAYER) &&
    m.queryRenderedFeatures(event.point, { layers: [PRICE_LAYER] }).length
  )
    return;
  const mapZoom = m.getZoom();
  const rasterKinds = inspectableLayers(state.overlays, mapZoom);
  const clicked = clickedFeatures(m, event.point, {
    ...state.overlays,
    buildings: state.buildings,
  });
  const cluster = clickedAggregate(
    m,
    [...clicked.points, ...clicked.summaries],
    event.point,
  );
  const clusterZoom = clusterZoomTarget(cluster, mapZoom, m.getMaxZoom());
  if (clusterZoom) return void m.easeTo(clusterZoom);
  actions.reset();
  if (clicked.points.length) actions.closePlace();
  // Any click on a place opens its analysis, whichever layers are switched on.
  else if (mapZoom >= PLACE_ZOOM)
    actions.openPlace({ lng: event.lngLat.lng, lat: event.lngLat.lat });
  if (!rasterKinds.length && !clicked.points.length) return;
  actions.inspect(rasterKinds, clicked);
}
