import type { Map as MapLibreMap, StyleSpecification } from "maplibre-gl";

/** First-party street basemap: a persistent local mirror of OpenFreeMap. */
export const BASE_STYLE_URL = "/api/v1/map/base/style.json";

const local = (value: unknown, origin: string) =>
  typeof value === "string" && value.startsWith("/") ? origin + value : value;

/**
 * MapLibre needs absolute URLs for sprites and glyphs. Build them by string
 * concatenation: `new URL()` would percent-encode the `{fontstack}` template.
 */
export function absolutizeStyle(
  style: StyleSpecification,
  origin: string,
): StyleSpecification {
  const next = { ...style } as Record<string, unknown>;
  next.sprite = local(style.sprite, origin);
  next.glyphs = local(style.glyphs, origin);
  next.sources = Object.fromEntries(
    Object.entries(style.sources).map(([id, source]) => {
      const tiles = (source as { tiles?: unknown[] }).tiles;
      return [
        id,
        tiles
          ? { ...source, tiles: tiles.map((tile) => local(tile, origin)) }
          : source,
      ];
    }),
  );
  return next as unknown as StyleSpecification;
}

/** The basemap's first label layer; overlays inserted below it keep labels readable. */
export function firstLabelLayerId(map: Pick<MapLibreMap, "getStyle">) {
  return map.getStyle().layers?.find((layer) => layer.type === "symbol")?.id;
}
