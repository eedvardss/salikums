import test from "node:test";
import assert from "node:assert/strict";
import sharp from "sharp";
import {
  archiveTileRequest,
  cropArchiveTile,
  ARCHIVE_GUTTER,
} from "../lib/map-history-archive.ts";

test("padded WMS requests retain exactly adjoining tile interiors", () => {
  const a = archiveTileRequest(7, 72, 38),
    south = archiveTileRequest(7, 72, 39);
  const pixel = (a.bounds[2] - a.bounds[0]) / a.size;
  assert.equal(a.size, 544);
  assert.ok(
    Math.abs(
      a.bounds[1] +
        ARCHIVE_GUTTER * pixel -
        (south.bounds[3] - ARCHIVE_GUTTER * pixel),
    ) < 1e-7,
  );
  assert.ok(
    Math.abs(
      a.bounds[3] -
        ARCHIVE_GUTTER * pixel -
        20037508.342789244 * (1 - (2 * 38) / 128),
    ) < 1e-7,
  );
});

test("crop removes transparent WMS edge pixels without stretching or filling real coverage gaps", async () => {
  const width = 544,
    data = Buffer.alloc(width * width * 4);
  for (let y = 16; y < 528; y++)
    for (let x = 16; x < 528; x++) {
      const i = (y * width + x) * 4;
      data[i] = x % 256;
      data[i + 1] = y % 256;
      data[i + 2] = 101;
      data[i + 3] = 255;
    }
  data[(200 * width + 200) * 4 + 3] = 0; // genuine scan cut-out must remain transparent
  const input = await sharp(data, {
    raw: { width, height: width, channels: 4 },
  })
    .png()
    .toBuffer();
  const { data: out, info } = await sharp(await cropArchiveTile(input))
    .raw()
    .toBuffer({ resolveWithObject: true });
  assert.equal(info.width, 512);
  assert.equal(info.height, 512);
  // WebP is lossy for colour (visually lossless); transparency stays exact.
  const close = (a, b) => Math.abs(a - b) <= 4;
  assert.ok(
    close(out[0], 16) && close(out[1], 16) && close(out[2], 101),
    `${[...out.subarray(0, 3)]}`,
  );
  assert.equal(out[3], 255);
  for (let x = 0; x < 512; x++) assert.equal(out[(511 * 512 + x) * 4 + 3], 255);
  assert.equal(out[(184 * 512 + 184) * 4 + 3], 0);
});
