export const INTERNET_KINDS = [
  "internetCoverage",
  "internetFixed",
  "internetMobile",
] as const;
export const INTERNET_MODES = ["Visi", "Fiksētais", "Mobilais"];
export const INTERNET_LAYERS = Object.fromEntries(
  INTERNET_KINDS.map((kind, index) => [
    kind,
    {
      label:
        index === 0
          ? "Interneta ātrums"
          : `${INTERNET_MODES[index]} internets`,
      group: "Savienojumi",
      minzoom: 5,
      maxzoom: 18,
      tileUrl: `/api/v1/map/internet/${kind}/{z}/{x}/{y}.png?v=speed5`,
      inspectable: true,
      bounds: [20.9, 55.6, 28.3, 58.15] as [number, number, number, number],
      sourceUrl: "https://www.platjoslaskarte.lv/",
      attribution:
        "Platjoslas karte · Satiksmes ministrija · Elektroniskie sakari · SPRK",
      description:
        "Oficiālās Platjoslas kartes vietējais ātrumu režģis. Krāsas rāda publicētā maksimālā lejupielādes ātruma klases; klikšķini vietā, lai redzētu avota vērtību. Krāsa neapliecina konkrētas ēkas pieslēgumu, pieejamu piedāvājumu vai faktisko ātrumu. Operatorus un precīzu adreses informāciju pārbaudi avotā.",
    },
  ]),
);
export function internetKind(layers: Partial<Record<string, boolean>>) {
  return INTERNET_KINDS.find((kind) => layers[kind]);
}
export function internetScale(zoom: number, kind = "internetCoverage", gridReady = false) {
  if (gridReady && kind !== "internetFixed" && zoom < 14) return "Pārklājuma režģis · lejupielādes ātrums";
  const scale = 559082264 / 2 ** Math.floor(zoom);
  return scale >= 1e6
    ? "Administratīvo teritoriju maksimumi"
    : scale >= 80000
      ? "Teritoriju maksimumi"
      : scale >= 40000
        ? "Apkaimju maksimumi"
        : "Adreses un režģa detalizācija";
}
