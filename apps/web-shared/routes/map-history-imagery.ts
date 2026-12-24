import { encodeTileWebp } from "../lib/map-history-archive";
import { getHistoricMap } from "../lib/map-history-catalog";
import { storedTile, tileKey } from "../lib/map-history-store";

const EMPTY_PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAAC0lEQVR4nGNgAAIAAAUAAXpeqz8AAAAASUVORK5CYII=",
  "base64",
);
// Completed orthophoto cycles are archives; their tiles do not change.
const CACHE_CONTROL =
  "public, max-age=2592000, stale-while-revalidate=31536000";

export async function GET(
  _request: Request,
  context: {
    params: Promise<{
      period: string;
      level: string;
      row: string;
      column: string;
    }>;
  },
) {
  const { period, level, row, column } = await context.params;
  const map = getHistoricMap(period);
  if (
    !map ||
    map.type !== "native" ||
    ![level, row, column].every((v) => /^\d+$/.test(v)) ||
    +level > 11 ||
    +row > 100000 ||
    +column > 100000
  )
    return new Response("Invalid tile", { status: 400 });
  const { tile, hit } = await storedTile(
    tileKey("imagery", period, level, row, column),
    async () => {
      try {
        const upstream = await fetch(
          `https://wms.lgia.gov.lv/open/rest/services/OPEN_DATA/${map.service}/MapServer/tile/${level}/${row}/${column}`,
          { cache: "no-store", signal: AbortSignal.timeout(20000) },
        );
        // An absent tile is a normal coverage edge, not a service failure.
        if (upstream.status === 404 || upstream.status === 204) return "empty";
        const contentType = upstream.headers.get("content-type") || "";
        if (!upstream.ok || !contentType.startsWith("image/")) return null;
        const bytes = new Uint8Array(await upstream.arrayBuffer());
        // JPEG stays as delivered; PNG (with transparency) is stored as WebP.
        return contentType.startsWith("image/png")
          ? {
              bytes: new Uint8Array(await encodeTileWebp(bytes)),
              contentType: "image/webp",
            }
          : { bytes, contentType };
      } catch {
        return null;
      }
    },
  );
  if (!tile)
    return new Response("Historical imagery unavailable", { status: 502 });
  const headers = {
    "Cache-Control": CACHE_CONTROL,
    "X-Tile-Cache": hit ? "hit" : "miss",
  };
  return tile === "empty"
    ? new Response(EMPTY_PNG, {
        headers: { ...headers, "Content-Type": "image/png" },
      })
    : new Response(tile.bytes, {
        headers: { ...headers, "Content-Type": tile.contentType },
      });
}
