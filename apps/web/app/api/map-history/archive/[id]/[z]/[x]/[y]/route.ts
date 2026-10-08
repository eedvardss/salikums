import { archiveTileRequest, cropArchiveTile } from "@/lib/map-history-archive";
import { getHistoricMap } from "@/lib/map-history-catalog";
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
    +z > 18 ||
    +x >= 2 ** +z ||
    +y >= 2 ** +z
  )
    return new Response("Invalid map tile", { status: 400 });
  const tile = archiveTileRequest(+z, +x, +y);
  const query = new URLSearchParams({
    SERVICE: "WMS",
    VERSION: "1.1.1",
    REQUEST: "GetMap",
    LAYERS: id,
    STYLES: "",
    SRS: "EPSG:3857",
    BBOX: tile.bounds.join(","),
    WIDTH: String(tile.size),
    HEIGHT: String(tile.size),
    FORMAT: "image/png",
    TRANSPARENT: "TRUE",
  });
  try {
    const r = await fetch(
      `https://kartes.lndb.lv/app/services/${id}/ows/?${query}`,
      { next: { revalidate: 86400 }, signal: AbortSignal.timeout(25000) },
    );
    if (!r.ok || !r.headers.get("content-type")?.startsWith("image/"))
      return new Response("Archive image unavailable", {
        status: 502,
        headers: { "Cache-Control": "no-store" },
      });
    const image = await cropArchiveTile(new Uint8Array(await r.arrayBuffer()));
    return new Response(new Uint8Array(image), {
      headers: {
        "Content-Type": "image/png",
        "Cache-Control": "public, max-age=86400, stale-while-revalidate=604800",
      },
    });
  } catch {
    return new Response("Archive image unavailable", {
      status: 502,
      headers: { "Cache-Control": "no-store" },
    });
  }
}
