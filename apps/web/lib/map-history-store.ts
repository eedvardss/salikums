import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import path from "node:path";

/**
 * Permanent on-disk store for historical map tiles. Archive scans and old
 * orthophoto cycles never change, so a tile fetched once is kept for good.
 * Tiles the source reports as absent are remembered as `.empty` markers;
 * failed requests are never stored.
 */
// A runtime cache outside the app: the turbopackIgnore comments keep the build from
// tracing (and shipping) the whole repository into the server output.
const root =
  process.env.MAP_HISTORY_CACHE_DIR ||
  path.resolve(
    /*turbopackIgnore: true*/ process.cwd(),
    "../../.runtime/map-history",
  );

export type StoredTile =
  { bytes: Uint8Array<ArrayBuffer>; contentType: string } | "empty";

const types: Record<string, string> = {
  png: "image/png",
  jpg: "image/jpeg",
  webp: "image/webp",
};

const extensionFor = (contentType: string) =>
  Object.keys(types).find((ext) => contentType.startsWith(types[ext])) ?? null;

/** `parts` must already be validated (map id from the catalog, numeric coordinates). */
export const tileKey = (...parts: (string | number)[]) =>
  path.join(/*turbopackIgnore: true*/ root, ...parts.map(String));

export async function readTile(key: string): Promise<StoredTile | null> {
  for (const ext of Object.keys(types)) {
    try {
      return {
        bytes: new Uint8Array(
          await readFile(/*turbopackIgnore: true*/ `${key}.${ext}`),
        ),
        contentType: types[ext],
      };
    } catch {}
  }
  try {
    await readFile(/*turbopackIgnore: true*/ `${key}.empty`);
    return "empty";
  } catch {
    return null;
  }
}

async function atomicWrite(file: string, data: Uint8Array | string) {
  await mkdir(path.dirname(file), { recursive: true });
  const temp = `${file}.${process.pid}.${Date.now()}.tmp`;
  await writeFile(temp, data);
  await rename(temp, file);
}

async function storeTile(key: string, tile: StoredTile) {
  if (tile === "empty") return atomicWrite(`${key}.empty`, "");
  const ext = extensionFor(tile.contentType);
  if (ext) await atomicWrite(`${key}.${ext}`, tile.bytes);
}

const inFlight = new Map<string, Promise<StoredTile | null>>();

/**
 * Serve a stored tile, or fetch it once (concurrent requests share the
 * download) and keep it. `fetchTile` returns null for a transient failure.
 */
export async function storedTile(
  key: string,
  fetchTile: () => Promise<StoredTile | null>,
): Promise<{ tile: StoredTile | null; hit: boolean }> {
  const stored = await readTile(key);
  if (stored) return { tile: stored, hit: true };
  let pending = inFlight.get(key);
  if (!pending) {
    pending = fetchTile()
      .then(async (tile) => {
        if (tile) await storeTile(key, tile).catch(() => {});
        return tile;
      })
      .finally(() => inFlight.delete(key));
    inFlight.set(key, pending);
  }
  return { tile: await pending, hit: false };
}
