import type * as maplibregl from "maplibre-gl";
import { cadastralTile, LATVIA_TILE_BOUNDS } from "./map-layers";

const VZD_ATTRIBUTION =
  '© <a href="https://www.vzd.gov.lv/lv/inspire">Valsts zemes dienests</a> · CC BY 4.0';
const CADASTRE_ATTRIBUTION =
  '© <a href="https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atverti-telpiskie-dati">Valsts zemes dienests</a> · CC BY 4.0';

/** The official raster cadastre: a fallback until the vector one is confirmed. */
export function installRasterCadastre(map: maplibregl.Map) {
  for (const name of ["parcels", "buildings"] as const) {
    map.addSource(name, {
      type: "raster",
      tiles: [cadastralTile(name)],
      tileSize: 256,
      minzoom: 4,
      maxzoom: 20,
      bounds: LATVIA_TILE_BOUNDS,
      attribution: VZD_ATTRIBUTION,
    });
    map.addLayer({
      id: name,
      type: "raster",
      source: name,
      minzoom: 4,
      layout: { visibility: "none" },
      paint:
        name === "parcels"
          ? {
              "raster-opacity": [
                "interpolate",
                ["linear"],
                ["zoom"],
                4,
                0.08,
                7,
                0.18,
                10,
                0.4,
                13,
                1,
              ],
              "raster-saturation": -1,
              "raster-brightness-max": 0.3,
            }
          : { "raster-opacity": 0.38 },
    });
  }
}

type CadastreManifest = {
  tiles: string[];
  minzoom: number;
  maxzoom: number;
  bounds: [number, number, number, number];
};

const hoverOpacity = (visible: number): maplibregl.ExpressionSpecification => [
  "case",
  ["boolean", ["feature-state", "parcelHover"], false],
  visible,
  0,
];

/** Official vector cadastre, drawn below the raster fallback it replaces. */
export function installVectorCadastre(
  map: maplibregl.Map,
  manifest: CadastreManifest,
  visible: { parcels: boolean; buildings: boolean },
) {
  map.addSource("cadastre-vector", {
    type: "vector",
    // One cadastral reference spans every tile fragment of the same parcel.
    promoteId: {
      parcels: "cadastral_reference",
      buildings: "cadastral_reference",
    },
    tiles: manifest.tiles,
    minzoom: manifest.minzoom,
    maxzoom: manifest.maxzoom,
    bounds: manifest.bounds,
    attribution: CADASTRE_ATTRIBUTION,
  });
  const source = { source: "cadastre-vector" } as const;
  const layers: maplibregl.LayerSpecification[] = [
    {
      ...source,
      id: "cadastre-parcel-hit",
      type: "fill",
      "source-layer": "parcels",
      minzoom: 13,
      layout: { visibility: "visible" },
      paint: {
        "fill-color": "#187d68",
        "fill-opacity": hoverOpacity(0.2),
        "fill-opacity-transition": { duration: 0 },
      },
    },
    {
      ...source,
      id: "cadastre-parcels",
      type: "line",
      "source-layer": "parcels",
      minzoom: 4,
      layout: { visibility: visible.parcels ? "visible" : "none" },
      paint: {
        "line-color": "#3f7167",
        "line-width": [
          "interpolate",
          ["linear"],
          ["zoom"],
          4,
          0.35,
          12,
          0.65,
          16,
          1.3,
        ],
        "line-opacity": [
          "interpolate",
          ["linear"],
          ["zoom"],
          4,
          0.12,
          9,
          0.25,
          13,
          0.75,
          16,
          0.95,
        ],
      },
    },
    {
      ...source,
      id: "cadastre-building-hit",
      type: "fill",
      "source-layer": "buildings",
      minzoom: 13,
      paint: {
        "fill-color": "#187d68",
        "fill-opacity": hoverOpacity(0.3),
        "fill-opacity-transition": { duration: 0 },
      },
    },
    {
      ...source,
      id: "cadastre-buildings",
      type: "fill",
      "source-layer": "buildings",
      minzoom: 12,
      layout: { visibility: visible.buildings ? "visible" : "none" },
      paint: {
        "fill-color": "#526e68",
        "fill-opacity": 0.24,
        "fill-outline-color": "#34564e",
      },
    },
    {
      ...source,
      id: "cadastre-parcel-hover",
      type: "line",
      "source-layer": "parcels",
      minzoom: 13,
      layout: { visibility: "visible" },
      paint: {
        "line-color": "#126c59",
        "line-width": 3,
        "line-opacity": hoverOpacity(1),
        "line-opacity-transition": { duration: 0 },
      },
    },
  ];
  for (const layer of layers) map.addLayer(layer, "parcels");
  map.setLayoutProperty("parcels", "visibility", "none");
  map.setLayoutProperty("buildings", "visibility", "none");
}

/** Show either the vector cadastre or its raster fallback, never both. */
export function showCadastre(
  map: maplibregl.Map,
  visible: { parcels: boolean; buildings: boolean },
  vector: boolean,
  checked: boolean,
) {
  const show = (id: string, on: boolean) => {
    if (map.getLayer(id))
      map.setLayoutProperty(id, "visibility", on ? "visible" : "none");
  };
  for (const kind of ["parcels", "buildings"] as const) {
    show(kind, visible[kind] && checked && !vector);
    show(`cadastre-${kind}`, visible[kind] && vector);
  }
  show("cadastre-parcel-hit", vector);
  show("cadastre-parcel-hover", vector);
}
