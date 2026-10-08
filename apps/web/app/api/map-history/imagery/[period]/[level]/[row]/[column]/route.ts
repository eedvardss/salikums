import { getHistoricMap } from "@/lib/map-history-catalog";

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
  const service = map.service;
  try {
    const upstream = await fetch(
      `https://wms.lgia.gov.lv/open/rest/services/OPEN_DATA/${service}/MapServer/tile/${level}/${row}/${column}`,
      { next: { revalidate: 86400 }, signal: AbortSignal.timeout(20000) },
    );
    // An absent cached tile is a normal coverage edge, not a service failure.
    if (upstream.status === 404 || upstream.status === 204) {
      const empty = Buffer.from(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAAC0lEQVR4nGNgAAIAAAUAAXpeqz8AAAAASUVORK5CYII=",
        "base64",
      );
      return new Response(empty, {
        headers: {
          "Content-Type": "image/png",
          "Cache-Control": "public, max-age=86400",
        },
      });
    }
    const contentType = upstream.headers.get("content-type") || "";
    if (!upstream.ok || !contentType.startsWith("image/"))
      return new Response("Historical imagery unavailable", { status: 502 });
    return new Response(await upstream.arrayBuffer(), {
      headers: {
        "Content-Type": contentType,
        "Cache-Control": "public, max-age=86400, stale-while-revalidate=604800",
      },
    });
  } catch {
    return new Response("Historical imagery unavailable", { status: 502 });
  }
}
