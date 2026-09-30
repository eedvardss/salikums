import { readFile } from "node:fs/promises";
import path from "node:path";

export const runtime = "nodejs";
const allowed = new Set(["maplibre-gl-worker.mjs", "maplibre-gl-shared.mjs"]);
// Serve the installed renderer's matching worker modules from our own origin.
export async function GET(
  _request: Request,
  { params }: { params: Promise<{ asset: string }> },
) {
  const { asset } = await params;
  if (!allowed.has(asset)) return new Response("Not found", { status: 404 });
  const file = path.join(process.cwd(), "node_modules/maplibre-gl/dist", asset);
  return new Response(await readFile(file, "utf8"), {
    headers: {
      "Content-Type": "text/javascript; charset=utf-8",
      "Cache-Control": "public, max-age=3600",
      "X-Content-Type-Options": "nosniff",
    },
  });
}
