import { MapboxOverlay } from "@deck.gl/mapbox";
import type { Map as MapLibreMap } from "maplibre-gl";

// loaders.gl logs every cancelled tile load (a tile left the view or 3D was
// switched off) with console.error, which Next's dev overlay shows as a failure.
// Cancellations are expected; genuine failures are still logged.
const quietConsole = globalThis as { __realityQuiet?: boolean };
if (typeof console !== "undefined" && !quietConsole.__realityQuiet) {
  quietConsole.__realityQuiet = true;
  const report = console.error.bind(console);
  console.error = (...args: unknown[]) => {
    if (
      typeof args[0] === "string" &&
      args[0].startsWith("A 3D tile failed to load:") &&
      /abort/i.test(args[0])
    )
      return;
    report(...args);
  };
}

/** A tile that failed once is never asked for again by the tileset, so retry here. */
export async function fetchWithRetry(
  url: string,
  init: RequestInit,
): Promise<Response> {
  const delays = [150, 500, 1500];
  // The tileset is being torn down (3D off, scene left the view): nobody awaits
  // these requests any more. Settling them with an error would make loaders.gl
  // log "A 3D tile failed to load", so they simply never settle.
  const forgotten = () => new Promise<Response>(() => {});
  for (let attempt = 0; ; attempt++) {
    if (init.signal?.aborted) return forgotten();
    try {
      const response = await fetch(url, init);
      if (response.status < 500 || attempt >= delays.length) return response;
    } catch (error) {
      if (init.signal?.aborted) return forgotten();
      if (attempt >= delays.length) throw error;
    }
    await new Promise((resolve) => setTimeout(resolve, delays[attempt]));
  }
}

// One deck.gl renderer per map, shared by the 3D photo model and the GEO RĪGA
// building models (which are alternatives). Recreating it on the same MapLibre
// context can reuse a finalized device and never load a tile, so it lives
// until the map is removed; turning a 3D view off only empties its layers.
const overlays = new WeakMap<MapLibreMap, MapboxOverlay>();

export function sharedDeckOverlay(map: MapLibreMap): MapboxOverlay {
  const existing = overlays.get(map);
  if (existing) return existing;
  const overlay = new MapboxOverlay({
    interleaved: true,
    useDevicePixels: Math.min(window.devicePixelRatio, 1.5),
    layers: [],
  });
  overlays.set(map, overlay);
  map.addControl(overlay);
  map.once("remove", () => {
    overlay.finalize();
    overlays.delete(map);
  });
  return overlay;
}
