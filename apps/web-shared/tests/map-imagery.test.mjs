import { test } from "node:test";
import assert from "node:assert/strict";
import { photoLevel, photoTileSize } from "../lib/map-imagery.ts";

test("photo tiles stay at least one device pixel per image pixel at every zoom", () => {
  for (const dpr of [1, 1.5, 2, 3]) {
    const size = photoTileSize(dpr);
    for (let zoom = 4; zoom <= 16.6; zoom += 0.05) {
      const level = photoLevel(zoom, size);
      if (level >= 17) continue; // imagery ends here; closer zooms overscale it
      const imagePixelsPerCssPixel = 512 / (size * 2 ** (zoom - level));
      assert.ok(
        imagePixelsPerCssPixel >= dpr - 1e-6,
        `dpr ${dpr} zoom ${zoom.toFixed(2)}: ${imagePixelsPerCssPixel}`,
      );
    }
  }
});

test("source zoom is capped where imagery ends and never negative", () => {
  assert.equal(photoLevel(19, photoTileSize(2)), 17);
  assert.equal(photoLevel(0, photoTileSize(1)), 0);
});
