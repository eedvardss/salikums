#!/usr/bin/env node
/**
 * Prefill the permanent historical-map tile store by requesting tiles through
 * the running site (the routes store each tile on first fetch).
 *
 *   node --experimental-strip-types scripts/warm-map-history.mjs --dry-run
 *   node --experimental-strip-types scripts/warm-map-history.mjs --kind archive
 *   node --experimental-strip-types scripts/warm-map-history.mjs --kind imagery --place Rīga --max-level 9
 *
 * Options: --base URL (default http://127.0.0.1:3000), --kind archive|imagery|all
 * (default archive), --map ID, --place NAME (extent of that place's archive maps),
 * --bbox w,s,e,n, --max-zoom N (archive), --max-level N (imagery),
 * --scope local|all (default local: town plans and their surroundings; all adds
 * regional and country maps), --concurrency N (default 4), --dry-run. Imagery is
 * country-wide, so it needs --place, --bbox or --map with an explicit --max-level.
 * Without --map, maps that would need more than LARGE_MAP tiles (country-wide
 * sheets) are skipped.
 */
import { parseArgs } from "node:util";
import { HISTORIC_MAPS } from "../lib/map-history-catalog.ts";
import {
  archiveTiles,
  isLocalMap,
  nativeTiles,
  placeBounds,
} from "../lib/map-history-warm.ts";

const { values: opt } = parseArgs({
  options: {
    base: { type: "string", default: "http://127.0.0.1:3000" },
    kind: { type: "string", default: "archive" },
    map: { type: "string" },
    place: { type: "string" },
    bbox: { type: "string" },
    "max-zoom": { type: "string" },
    "max-level": { type: "string" },
    scope: { type: "string", default: "local" },
    concurrency: { type: "string", default: "4" },
    "dry-run": { type: "boolean", default: false },
  },
});
const fail = (message) => {
  console.error(message);
  process.exit(2);
};
let area = null;
if (opt.bbox) {
  area = opt.bbox.split(",").map(Number);
  if (area.length !== 4 || area.some((v) => !Number.isFinite(v)))
    fail("--bbox must be w,s,e,n in degrees");
} else if (opt.place) {
  area = placeBounds(opt.place);
  if (!area) fail(`No archive maps for place "${opt.place}"`);
}
const kinds = opt.kind === "all" ? ["archive", "imagery"] : [opt.kind];
if (kinds.some((k) => !["archive", "imagery"].includes(k)))
  fail("--kind must be archive, imagery or all");
if (kinds.includes("imagery") && !area && !opt.map)
  fail("Imagery covers all of Latvia: pass --place, --bbox or --map.");
if (kinds.includes("imagery") && !opt["max-level"])
  fail("Pass --max-level for imagery (0–11; check the count with --dry-run).");

if (!["local", "all"].includes(opt.scope)) fail("--scope must be local or all");

const LARGE_MAP = 20000;
const maps = HISTORIC_MAPS.filter((m) =>
  opt.map
    ? m.id === opt.map
    : m.type !== "archive" || opt.scope === "all" || isLocalMap(m),
);
if (opt.map && !maps.length) fail(`No historical map with id "${opt.map}"`);
const tiles = [];
for (const map of maps) {
  const start = tiles.length;
  const source =
    map.type === "archive" && kinds.includes("archive")
      ? archiveTiles(map, area, opt["max-zoom"] && +opt["max-zoom"])
      : map.type === "native" && kinds.includes("imagery")
        ? nativeTiles(map, area, +opt["max-level"])
        : [];
  for (const tile of source) tiles.push(tile);
  if (!opt.map && !area && tiles.length - start > LARGE_MAP) {
    console.log(
      `skipped  ${map.id}  ${map.date}  ${map.name}: ${tiles.length - start} tiles (pass --map ${map.id} and --max-zoom to include)`,
    );
    tiles.length = start;
  }
}
const perMap = Object.groupBy(tiles, (t) => t.map);
for (const [id, list] of Object.entries(perMap)) {
  const map = HISTORIC_MAPS.find((m) => m.id === id);
  console.log(
    `${String(list.length).padStart(7)}  ${id}  ${map.date}  ${map.name}`,
  );
}
console.log(`${String(tiles.length).padStart(7)}  tiles in total`);
if (opt["dry-run"] || !tiles.length) process.exit(0);

let done = 0,
  hits = 0,
  failed = 0,
  failures = [],
  bytes = 0,
  next = 0;
const started = Date.now();
async function worker() {
  while (next < tiles.length) {
    const tile = tiles[next++];
    for (let attempt = 0; attempt < 3; attempt++) {
      let reason = "network error";
      try {
        const r = await fetch(`${opt.base}/api/map-history/${tile.path}`);
        reason = `HTTP ${r.status}`;
        const body = await r.arrayBuffer();
        if (r.ok) {
          bytes += body.byteLength;
          if (r.headers.get("x-tile-cache") === "hit") hits++;
          break;
        }
        if (r.status === 400) break;
      } catch {}
      if (attempt === 2) {
        failed++;
        if (failures.length < 10) failures.push(`${tile.path} (${reason})`);
      }
      else
        await new Promise((resolve) =>
          setTimeout(resolve, 1000 * 3 ** attempt),
        );
    }
    if (++done % 200 === 0 || done === tiles.length) {
      const seconds = (Date.now() - started) / 1000;
      process.stdout.write(
        `\r${done}/${tiles.length} · ${hits} already stored · ${failed} failed · ${(bytes / 1e6).toFixed(0)} MB · ${(done / seconds).toFixed(1)}/s   `,
      );
    }
  }
}
await Promise.all(
  Array.from({ length: Math.max(1, Math.min(8, +opt.concurrency)) }, worker),
);
console.log(
  failed
    ? `\n${failed} tiles failed; rerun to retry them. First failures:\n  ${failures.join("\n  ")}`
    : "\nDone.",
);
process.exit(failed ? 1 : 0);
