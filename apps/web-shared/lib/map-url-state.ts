import { MAP_LAYER_KINDS } from "./map-catalog";
import { parseBuildingModel, type BuildingModel } from "./map-georiga-3d";
import { rigaNoiseSelection, selectRigaNoise } from "./map-noise";

/** The explorer's shareable state, kept in the `/map` query string. */
export type MapSelection = { kind: "company" | "address"; id: string };
export type MapUrlState = {
  camera: {
    center: [number, number];
    zoom: number;
    bearing: number;
    pitch: number;
  };
  /** The URL carried a camera, so restoring a selection must not move it. */
  hasCamera: boolean;
  selection: MapSelection | null;
  photo: boolean;
  parcels: boolean;
  buildings: boolean;
  buildings3d: boolean;
  /** Which 3D buildings: the default per base map, or a GEO RĪGA model. */
  buildingModel: BuildingModel;
  overlays: Partial<Record<string, boolean>>;
};

const DEFAULT_CENTER: [number, number] = [24.6, 56.9];
const DEFAULT_ZOOM = 6.5;
const PRICE_KINDS = ["land", "house", "apartment"];

export function readMapUrl(search: string): MapUrlState {
  const params = new URLSearchParams(search);
  const lat = Number(params.get("lat"));
  const lng = Number(params.get("lng"));
  const z = Number(params.get("z"));
  const bearing = Number(params.get("b"));
  const hasCamera =
    params.has("lat") &&
    params.has("lng") &&
    lat >= 55 &&
    lat <= 59 &&
    lng >= 20 &&
    lng <= 29;
  const company = params.get("company");
  const address = params.get("address");
  const overlays: Partial<Record<string, boolean>> = Object.fromEntries(
    MAP_LAYER_KINDS.map((kind) => [kind, params.get(kind) === "1"]),
  );
  overlays.internetSlowOnly =
    overlays.internetCoverage && params.get("speedFocus") === "slow";
  const noise = rigaNoiseSelection(overlays);
  return {
    camera: {
      center: hasCamera ? [lng, lat] : DEFAULT_CENTER,
      zoom: hasCamera && z >= 4 && z <= 20 ? z : DEFAULT_ZOOM,
      bearing: Number.isFinite(bearing) ? bearing % 360 : 0,
      pitch: Math.max(0, Math.min(60, Number(params.get("p")) || 0)),
    },
    hasCamera,
    selection:
      company && /^\d{5,11}$/.test(company)
        ? { kind: "company", id: company }
        : address && /^\d{9}$/.test(address)
          ? { kind: "address", id: address }
          : null,
    photo: params.get("base") === "photo",
    parcels: params.get("parcels") === "1",
    buildings: params.get("buildings") === "1",
    buildings3d: params.get("3d") === "1",
    buildingModel: parseBuildingModel(params.get("3dm")),
    overlays: selectRigaNoise(
      overlays,
      noise.source,
      noise.period,
      noise.enabled,
    ),
  };
}

/**
 * The query for the current view. Walk travel settings and the price map are
 * owned by their own controls, so they are carried over from `current`.
 */
export function mapUrlQuery(
  state: Omit<MapUrlState, "hasCamera"> & {
    /** Null while the 15-minute view is closed. */
    walk: { origin: [number, number] | null } | null;
  },
  current: URLSearchParams,
) {
  const { camera } = state;
  const params = new URLSearchParams({
    lat: camera.center[1].toFixed(5),
    lng: camera.center[0].toFixed(5),
    z: camera.zoom.toFixed(2),
    b: camera.bearing.toFixed(1),
    p: camera.pitch.toFixed(1),
  });
  if (state.walk) {
    if (state.walk.origin)
      params.set("walk", state.walk.origin.map((v) => v.toFixed(5)).join(","));
    for (const key of ["minutes", "travel"]) {
      const value = current.get(key);
      if (value !== null) params.set(key, value);
    }
  }
  if (state.overlays.internetCoverage && state.overlays.internetSlowOnly)
    params.set("speedFocus", "slow");
  const prices = current.get("prices");
  if (prices && PRICE_KINDS.includes(prices)) params.set("prices", prices);
  if (state.selection) params.set(state.selection.kind, state.selection.id);
  if (state.photo) params.set("base", "photo");
  if (state.parcels) params.set("parcels", "1");
  if (state.buildings) params.set("buildings", "1");
  params.set("3d", state.buildings3d ? "1" : "0");
  if (state.buildingModel !== "auto") params.set("3dm", state.buildingModel);
  for (const kind of MAP_LAYER_KINDS)
    if (state.overlays[kind]) params.set(kind, "1");
  return params;
}
