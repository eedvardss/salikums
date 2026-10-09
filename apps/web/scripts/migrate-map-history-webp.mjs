#!/usr/bin/env node
/**
 * One-off: re-encode the stored historical map tiles as WebP (~10× smaller,
 * visually lossless). Archive tiles move from archive/v3/*.png to the current
 * archive/v<ARCHIVE_TILE_VERSION>/*.webp; LĢIA imagery PNG tiles become .webp
 * in place (JPEG tiles are left as delivered). Each WebP is written before its
 * PNG is removed, so the run is safe to interrupt and resume.
 *
 *   node --experimental-strip-types scripts/migrate-map-history-webp.mjs [--dry-run]
 */
import {
  mkdir,
  readFile,
  readdir,
  rename,
  rmdir,
  unlink,
  writeFile,
} from "node:fs/promises";
import path from "node:path";
import { ARCHIVE_TILE_VERSION } from "../lib/map-history-catalog.ts";
import { encodeTileWebp } from "../lib/map-history-archive.ts";

const root =
  process.env.MAP_HISTORY_CACHE_DIR ||
  path.resolve(import.meta.dirname, "../../../.runtime/map-history");
const dryRun = process.argv.includes("--dry-run");

async function* pngs(dir) {
  let entries;
  try {
    entries = await readdir(dir, { withFileTypes: true });
  } catch {
    return;
  }
  for (const entry of entries) {
    const file = path.join(dir, entry.name);
    if (entry.isDirectory()) yield* pngs(file);
    else if (entry.name.endsWith(".png")) yield file;
  }
}

async function removeEmptyDirs(dir) {
  let entries;
  try {
    entries = await readdir(dir, { withFileTypes: true });
  } catch {
    return;
  }
  for (const entry of entries)
    if (entry.isDirectory()) await removeEmptyDirs(path.join(dir, entry.name));
  if ((await readdir(dir)).length === 0) await rmdir(dir);
}

const jobs = [];
const archiveFrom = path.join(root, "archive", "v3");
const archiveTo = path.join(root, "archive", `v${ARCHIVE_TILE_VERSION}`);
for await (const file of pngs(archiveFrom))
  jobs.push([
    file,
    path
      .join(archiveTo, path.relative(archiveFrom, file))
      .replace(/\.png$/, ".webp"),
  ]);
for await (const file of pngs(path.join(root, "imagery")))
  jobs.push([file, file.replace(/\.png$/, ".webp")]);
console.log(`${jobs.length} PNG tiles to convert under ${root}`);
if (dryRun || !jobs.length) process.exit(0);

let next = 0,
  done = 0,
  before = 0,
  after = 0,
  failed = 0;
const started = Date.now();
async function worker() {
  while (next < jobs.length) {
    const [from, to] = jobs[next++];
    try {
      const png = await readFile(from);
      const webp = await encodeTileWebp(png);
      await mkdir(path.dirname(to), { recursive: true });
      const temp = `${to}.${process.pid}.tmp`;
      await writeFile(temp, webp);
      await rename(temp, to);
      await unlink(from);
      before += png.length;
      after += webp.length;
    } catch (error) {
      failed++;
      console.error(`\n${from}: ${error.message}`);
    }
    if (++done % 1000 === 0 || done === jobs.length)
      process.stdout.write(
        `\r${done}/${jobs.length} · ${(before / 1e9).toFixed(2)} GB → ${(after / 1e9).toFixed(2)} GB · ${(done / ((Date.now() - started) / 1000)).toFixed(0)}/s   `,
      );
  }
}
await Promise.all(Array.from({ length: 8 }, worker));
await removeEmptyDirs(archiveFrom);
console.log(failed ? `\n${failed} tiles failed; rerun to retry.` : "\nDone.");
process.exit(failed ? 1 : 0);
