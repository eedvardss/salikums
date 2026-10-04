import type { RasterSourceSpecification } from "maplibre-gl";

/** Open imagery served as prebuilt Web Mercator tiles; no account or API key. */
export const PHOTO_MAP = {
  label: "Foto karte · 2016–2018",
  vintage: "2016–2018",
  description:
    "Latvijas aerofoto: 2016–2018, LĢIA. Attēlus nodrošina VersaTiles; uzņemšanas laiks ārpus Latvijas atšķiras.",
  sourceUrl: "https://versatiles.org/sources/",
  licenceUrl: "https://creativecommons.org/licenses/by/4.0/",
} as const;

/** Same imagery, served from the local persistent cache (instant when warm). */
export const PHOTO_TILE_URL = "/api/v1/map/photo/{z}/{x}/{y}.webp";
export const PHOTO_MAX_ZOOM = 17;

/**
 * Tiles are 512px images. MapLibre picks the source zoom round(zoom + log2(512 /
 * tileSize)); choosing the tile size from the screen density makes every image
 * pixel at least one device pixel at any zoom (sharp, never upscaled), without
 * the 4x tile count of simply halving the size.
 */
export function photoTileSize(pixelRatio = globalThis.devicePixelRatio || 1) {
  const offset = (Math.log2(Math.max(1, pixelRatio)) + 0.5) / 2;
  return Math.floor(512 * 2 ** -offset);
}

/** Source zoom MapLibre requests at a map zoom (raster sources round it). */
export function photoLevel(zoom: number, tileSize = photoTileSize()) {
  return Math.min(
    PHOTO_MAX_ZOOM,
    Math.max(0, Math.round(zoom + Math.log2(512 / tileSize))),
  );
}

export function photoMapSource(): RasterSourceSpecification {
  return {
    type: "raster",
    tiles: [PHOTO_TILE_URL],
    tileSize: photoTileSize(),
    minzoom: 0,
    // Latvia has native tiles through z17. The global catalog advertises z19,
    // but requesting those levels here returns 404. Overscale the final tile.
    maxzoom: PHOTO_MAX_ZOOM,
    attribution:
      '<a href="https://versatiles.org/sources/" target="_blank" rel="noopener">VersaTiles sources</a> · <a href="https://www.lgia.gov.lv/en/color-orthophoto-map-2016-2018-cycle-6" target="_blank" rel="noopener">Latvijā: © LĢIA, 2016–2018</a> · <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a>',
  };
}
