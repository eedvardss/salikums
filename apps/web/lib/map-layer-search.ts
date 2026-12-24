import {
  MAP_LAYERS,
  MAP_LAYER_GROUPS,
  MAP_LAYER_KINDS,
  isRigaLayer,
} from "./map-catalog";
import { GEORIGA_NOISE, GEORIGA_NOISE_KINDS } from "./map-georiga";
import { INTERNET_KINDS } from "./map-internet";
import { RIGA_NOISE_KINDS, RIGA_NOISE_SOURCES } from "./map-noise";

/** One entry of the layer list stands for all kinds its control switches between. */
export const INTERNET_ENTRY = "internetCoverage";
export const RIGA_NOISE_ENTRY = "noiseRiga";
export const GEORIGA_NOISE_ENTRY = GEORIGA_NOISE[0].kind;

const PRICE_SEARCH_TEXT = "cenu karte darījumu cenas price";
const RIGA_NOISE_SEARCH_TEXT = `${RIGA_NOISE_SOURCES.map((source) => source.label).join(" ")} nakts diennakts troksnis`;
const GEORIGA_NOISE_SEARCH_TEXT = `troksnis citi periodi ${GEORIGA_NOISE.map((item) => item.label).join(" ")} GEO RĪGA`;

const lower = (text: string) => text.toLocaleLowerCase("lv");

/** Riga noise and internet variants are chosen inside their one control. */
const isListed = (kind: string) =>
  (!RIGA_NOISE_KINDS.some((noise) => noise === kind) ||
    kind === RIGA_NOISE_ENTRY) &&
  (!GEORIGA_NOISE_KINDS.includes(kind) || kind === GEORIGA_NOISE_ENTRY) &&
  (!INTERNET_KINDS.some((item) => item === kind) || kind === INTERNET_ENTRY);

const searchText = (kind: string, group: string, riga: boolean) =>
  lower(
    [
      MAP_LAYERS[kind].label,
      group,
      kind === RIGA_NOISE_ENTRY ? RIGA_NOISE_SEARCH_TEXT : "",
      kind === GEORIGA_NOISE_ENTRY ? GEORIGA_NOISE_SEARCH_TEXT : "",
      riga ? "Rīga Rīgā GEO RĪGA" : "",
    ].join(" "),
  );

type LayerGroup = { group: string; kinds: string[] };

function groupsMatching(
  groups: readonly string[],
  query: string,
  riga: boolean,
): LayerGroup[] {
  return groups
    .map((group) => ({
      group,
      kinds: MAP_LAYER_KINDS.filter(
        (kind) =>
          isListed(kind) &&
          isRigaLayer(kind) === riga &&
          MAP_LAYERS[kind].group === group &&
          searchText(kind, group, riga).includes(lower(query)),
      ),
    }))
    .filter(({ kinds }) => kinds.length);
}

/** The layer list for a search text: country-wide groups, then Riga's own. */
export function searchLayers(query: string) {
  return {
    prices: !query || PRICE_SEARCH_TEXT.includes(lower(query)),
    national: groupsMatching(MAP_LAYER_GROUPS, query, false),
    // The city's own registers (apkaimes, borders, municipal land) lead the Rīga section.
    riga: groupsMatching(
      ["Pašvaldība", ...MAP_LAYER_GROUPS.filter((g) => g !== "Pašvaldība")],
      query,
      true,
    ),
  };
}
