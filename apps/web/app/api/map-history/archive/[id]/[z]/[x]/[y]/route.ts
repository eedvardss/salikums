import { archiveTileRequest, cropArchiveTile } from "@/lib/map-history-archive";
import { getHistoricMap } from "@/lib/map-history-catalog";
import { storedTile, tileKey } from "@/lib/map-history-store";

// Bump with the client `?v=` when the crop or rendering changes.
const ARCHIVE_TILE_VERSION = "v3";

const unavailable = () =>
  new Response("Archive image unavailable", {
    status: 502,
    headers: { "Cache-Control": "no-store" },
  });

export async function GET(
  _request: Request,
  context: { params: Promise<{ id: string; z: string; x: string; y: string }> },
) {
  const { id, z, x, y } = await context.params;
  const map = getHistoricMap(id);
  if (
    !map ||
    map.type !== "archive" ||
    ![z, x, y].every((v) => /^\d+$/.test(v)) ||
    // The client overzooms past the scan's own detail; never fetch or store more.
    +z > (map.maxZoom ?? 18) ||
    +x >= 2 ** +z ||
    +y >= 2 ** +z
  )
    return new Response("Invalid map tile", { status: 400 });
  const { tile, hit } = await storedTile(
    tileKey("archive", ARCHIVE_TILE_VERSION, id, z, x, y),
    async () => {
      const request = archiveTileRequest(+z, +x, +y);
      const query = new URLSearchParams({
        SERVICE: "WMS",
        VERSION: "1.1.1",
        REQUEST: "GetMap",
        LAYERS: id,
        STYLES: "",
        SRS: "EPSG:3857",
        BBOX: request.bounds.join(","),
        WIDTH: String(request.size),
        HEIGHT: String(request.size),
        FORMAT: "image/png",
        TRANSPARENT: "TRUE",
      });
      try {
        const r = await fetch(
          `https://kartes.lndb.lv/app/services/${id}/ows/?${query}`,
          { cache: "no-store", signal: AbortSignal.timeout(25000) },
        );
        if (!r.ok || !r.headers.get("content-type")?.startsWith("image/"))
          return null;
        const bytes = await cropArchiveTile(
          new Uint8Array(await r.arrayBuffer()),
        );
        return { bytes: new Uint8Array(bytes), contentType: "image/png" };
      } catch {
        return null;
      }
    },
  );
  if (!tile || tile === "empty") return unavailable();
  return new Response(tile.bytes, {
    headers: {
      "Content-Type": tile.contentType,
      // Versioned URL (?v=) and a scan that never changes.
      "Cache-Control": "public, max-age=31536000, immutable",
      "X-Tile-Cache": hit ? "hit" : "miss",
    },
  });
}
