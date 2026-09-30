import { readFile } from "node:fs/promises";
import path from "node:path";
export const runtime = "nodejs";
export async function GET() {
  if (
    process.env.NODE_ENV === "production" &&
    process.env.ATLAS_FONT_LICENSED !== "true"
  )
    return new Response(null, { status: 404 });
  const bytes = await readFile(
    path.join(process.cwd(), "assets/fonts/ABCArealVariable.woff2"),
  );
  return new Response(bytes, {
    headers: {
      "Content-Type": "font/woff2",
      "Cache-Control": "private, max-age=86400",
    },
  });
}
