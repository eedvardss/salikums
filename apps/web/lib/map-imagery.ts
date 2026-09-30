import type { RasterSourceSpecification } from "maplibre-gl";

/** Anonymous LĢIA cycle 3; never describe these historical photographs as current. */
export const PHOTO_MAP = {
  label: "Foto karte · 2007–2008",
  vintage: "2007–2008",
  description:
    "Vēsturiska LĢIA ortofotokarte (2007–2008). Apbūve un ainava kopš uzņemšanas var būt mainījusies.",
  sourceUrl: "https://www.lgia.gov.lv/lv/atvertie-dati",
  licenceUrl: "https://creativecommons.org/licenses/by/4.0/",
} as const;

/** The bounded backend reprojects the official EPSG:3059 cache to Web Mercator. */
export function photoMapSource(): RasterSourceSpecification {
  return {
    type: "raster",
    tiles: ["/api/v1/map/imagery/2007-2008/{z}/{x}/{y}.png"],
    tileSize: 256,
    minzoom: 6,
    // Available native imagery is ~1.32 m/px. z17 is already ~2× oversampled
    // across Latvia; let the GPU enlarge it at closer zooms instead of asking
    // the server to generate more tiles from the same source pixels.
    maxzoom: 17,
    bounds: [20.9, 55.6, 28.3, 58.15],
    attribution:
      '<a href="https://www.lgia.gov.lv/lv/atvertie-dati" target="_blank" rel="noopener">Ortofoto © LĢIA, 2007–2008</a> · <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a> · pārprojicēts',
  };
}
