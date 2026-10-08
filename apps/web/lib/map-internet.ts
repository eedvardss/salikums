import { LATVIA_TILE_BOUNDS } from "./map-layers";

export const INTERNET_KINDS = [
  "internetCoverage",
  "internetFixed",
  "internetMobile",
] as const;
const INTERNET_MODES = ["Visi", "Fiksētais", "Mobilais"];
export const INTERNET_LAYERS = Object.fromEntries(
  INTERNET_KINDS.map((kind, index) => [
    kind,
    {
      label:
        index === 0 ? "Interneta ātrums" : `${INTERNET_MODES[index]} internets`,
      group: "Savienojumi",
      minzoom: 5,
      maxzoom: 18,
      tileUrl: `/api/v1/map/internet/${kind}/{z}/{x}/{y}.png?v=speed5`,
      inspectable: true,
      bounds: LATVIA_TILE_BOUNDS,
      sourceUrl: "https://www.platjoslaskarte.lv/",
      attribution:
        "Platjoslas karte · Satiksmes ministrija · Elektroniskie sakari · SPRK",
      description:
        "Oficiālās Platjoslas kartes vietējais ātrumu režģis. Krāsas rāda publicētā maksimālā lejupielādes ātruma klases; klikšķini vietā, lai redzētu avota vērtību. Krāsa neapliecina konkrētas ēkas pieslēgumu, pieejamu piedāvājumu vai faktisko ātrumu. Operatorus un precīzu adreses informāciju pārbaudi avotā.",
    },
  ]),
);
