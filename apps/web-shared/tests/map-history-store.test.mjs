import assert from "node:assert/strict";
import { mkdtemp, readdir } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";

process.env.MAP_HISTORY_CACHE_DIR = await mkdtemp(
  path.join(tmpdir(), "map-history-"),
);
const { storedTile, tileKey, readTile } =
  await import("../lib/map-history-store.ts");
const { archiveMaxZoom, archiveTiles, lonLatTile, nativeTiles, placeBounds } =
  await import("../lib/map-history-warm.ts");
const { getHistoricMap } = await import("../lib/map-history-catalog.ts");

const png = new Uint8Array([137, 80, 78, 71, 1, 2, 3]);

test("a fetched tile is stored once and then served from disk", async () => {
  const key = tileKey("archive", "v3", "1", 5, 1, 2);
  let calls = 0;
  const fetchTile = async () => {
    calls++;
    return { bytes: png, contentType: "image/png" };
  };
  const [a, b] = await Promise.all([
    storedTile(key, fetchTile),
    storedTile(key, fetchTile),
  ]);
  assert.equal(calls, 1, "concurrent requests share one download");
  assert.equal(a.hit, false);
  assert.deepEqual(b.tile, a.tile);
  const again = await storedTile(key, fetchTile);
  assert.equal(again.hit, true);
  assert.equal(calls, 1);
  assert.deepEqual([...again.tile.bytes], [...png]);
  const files = await readdir(path.dirname(key));
  assert.deepEqual(files, ["2.png"], "no temporary files remain");
});

test("absent tiles are remembered, failures are not", async () => {
  const empty = tileKey("imagery", "first", 3, 4, 5);
  await storedTile(empty, async () => "empty");
  assert.equal(await readTile(empty), "empty");

  const failed = tileKey("imagery", "first", 3, 4, 6);
  assert.equal((await storedTile(failed, async () => null)).tile, null);
  assert.equal(await readTile(failed), null);
  let retried = false;
  await storedTile(failed, async () => {
    retried = true;
    return null;
  });
  assert.ok(retried, "a failed tile is fetched again next time");
});

test("archive zoom follows the map scale", () => {
  assert.equal(archiveMaxZoom("[1:2,100]", 57), 17);
  assert.equal(archiveMaxZoom("[aptuveni 1:13,200]", 57), 16);
  assert.equal(archiveMaxZoom("1:500 000", 57), 10);
  assert.equal(archiveMaxZoom(undefined, 57), 15);
});

test("tile enumeration covers the map extent and respects limits", () => {
  const [x, y] = lonLatTile(24.1, 56.95, 10);
  assert.deepEqual([x, y], [580, 313]);
  const map = getHistoricMap("34356");
  const tiles = [...archiveTiles(map, null, 8)];
  assert.ok(tiles.length > 0);
  assert.ok(
    tiles.every((t) => /^archive\/34356\/[5-8]\/\d+\/\d+\?v=4$/.test(t.path)),
  );
  assert.equal([...archiveTiles(map, [0, 0, 1, 1])].length, 0);

  const riga = placeBounds("rīga");
  assert.ok(riga && riga[0] < 24.1 && riga[2] > 24.1);
  const imagery = [...nativeTiles(getHistoricMap("second"), riga, 4)];
  assert.ok(imagery.length > 0);
  assert.ok(
    imagery.every((t) => /^imagery\/second\/[0-4]\/\d+\/\d+$/.test(t.path)),
  );
});
