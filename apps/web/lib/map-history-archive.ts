import sharp from "sharp";
import { mercatorTileBounds } from "./map-history-catalog.ts";

const ARCHIVE_TILE_SIZE = 512;
export const ARCHIVE_GUTTER = 16;
/** Visually lossless for scanned maps (checked at 2× zoom) and ~10× smaller than PNG. */
const WEBP = { quality: 90, alphaQuality: 90, effort: 4 } as const;

/** Re-encode a stored or fetched raster tile as WebP. */
export const encodeTileWebp = (bytes: Uint8Array) =>
  sharp(bytes).webp(WEBP).toBuffer();

/** WMS clips/antialiases its outer pixels. Render beyond the tile and crop that
 * border (including the reprojection resampling footprint), keeping the interior at exactly the original geographic resolution. */
export function archiveTileRequest(z: number, x: number, y: number) {
  const bounds = mercatorTileBounds(z, x, y);
  const padding =
    ((bounds[2] - bounds[0]) / ARCHIVE_TILE_SIZE) * ARCHIVE_GUTTER;
  return {
    bounds: [
      bounds[0] - padding,
      bounds[1] - padding,
      bounds[2] + padding,
      bounds[3] + padding,
    ],
    size: ARCHIVE_TILE_SIZE + 2 * ARCHIVE_GUTTER,
  };
}

export async function cropArchiveTile(bytes: Uint8Array) {
  return sharp(bytes)
    .extract({
      left: ARCHIVE_GUTTER,
      top: ARCHIVE_GUTTER,
      width: ARCHIVE_TILE_SIZE,
      height: ARCHIVE_TILE_SIZE,
    })
    .webp(WEBP)
    .toBuffer();
}
