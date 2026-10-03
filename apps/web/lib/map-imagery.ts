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

export function photoMapSource(): RasterSourceSpecification {
  return {
    type: "raster",
    tiles: ["https://tiles.versatiles.org/tiles/satellite/{z}/{x}/{y}"],
    tileSize: 512,
    minzoom: 0,
    // Latvia has native tiles through z17. The global catalog advertises z19,
    // but requesting those levels here returns 404. Overscale the final tile.
    maxzoom: 17,
    attribution:
      '<a href="https://versatiles.org/sources/" target="_blank" rel="noopener">VersaTiles sources</a> · <a href="https://www.lgia.gov.lv/en/color-orthophoto-map-2016-2018-cycle-6" target="_blank" rel="noopener">Latvijā: © LĢIA, 2016–2018</a> · <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a>',
  };
}
