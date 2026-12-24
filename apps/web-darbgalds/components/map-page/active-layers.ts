import type { MapExplorerState } from "@shared/components/use-map-explorer";
import type { Overlays } from "@shared/lib/map-layer-data";
import { GEORIGA_NOISE_KINDS } from "@shared/lib/map-georiga";
import { INTERNET_KINDS } from "@shared/lib/map-internet";
import {
  GEORIGA_NOISE_ENTRY,
  INTERNET_ENTRY,
  RIGA_NOISE_ENTRY,
  searchLayers,
} from "@shared/lib/map-layer-search";
import { RIGA_NOISE_KINDS } from "@shared/lib/map-noise";

/** Entries whose one control switches several kinds. */
const variants: Record<string, readonly string[]> = {
  [INTERNET_ENTRY]: INTERNET_KINDS,
  [GEORIGA_NOISE_ENTRY]: GEORIGA_NOISE_KINDS,
  [RIGA_NOISE_ENTRY]: RIGA_NOISE_KINDS,
};

const everyLayer = searchLayers("");
const everyEntry = [...everyLayer.national, ...everyLayer.riga].flatMap(
  ({ kinds }) => kinds,
);

/** How many of these entries of the layer list are switched on. */
export const entriesOn = (overlays: Overlays, entries: string[]) =>
  entries.filter((entry) =>
    (variants[entry] ?? [entry]).some((kind) => overlays[kind]),
  ).length;

/** How many layers are on, the base map aside. */
export const activeCount = ({ layers, prices }: MapExplorerState) =>
  entriesOn(layers.overlays, everyEntry) +
  [layers.parcels, layers.buildings, layers.buildings3d, prices.enabled].filter(
    Boolean,
  ).length;
