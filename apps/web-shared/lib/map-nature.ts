import {
  gatewayInfo,
  gatewayLegend,
  type OverlayInspection,
} from "./map-overlays";

function dap(
  key: string,
  label: string,
  description: string,
  minzoom: number,
  dataset: string,
) {
  return {
    label,
    description: `${description} Attālinājumā — vispārināts pārskats, tuvplānā — avota ģeometrija.`,
    minzoom,
    maxzoom: 18,
    group: "Daba un mežs",
    inspectable: true,
    tileUrl: `/api/v1/map/nature/${key}/{z}/{x}/{y}.png?v=local-points-2`,
    sourceUrl: `https://data.gov.lv/dati/dataset/${dataset}`,
    attribution: "DAP / Ozols · CC0",
    legendUrl: undefined as string | undefined,
  };
}
export const NATURE_OVERLAYS = {
  protectedAreas: dap(
    "protectedAreas",
    "Aizsargājamās teritorijas",
    "DAP īpaši aizsargājamo dabas teritoriju pamatrobežas. Robeža pati par sevi nenosaka visus izmantošanas ierobežojumus.",
    4,
    "ipasi-aizsargajamas-dabas-teritorijas",
  ),
  natureMonuments: dap(
    "natureMonuments",
    "Dabas pieminekļi",
    "DAP dabas pieminekļu teritorijas, tostarp aizsargājamie koki un ģeoloģiskie objekti. Klikšķiniet objektā, lai skatītu avota informāciju.",
    4,
    "ipasi-aizsargajamas-dabas-teritorijas",
  ),
  notableTrees: dap(
    "notableTrees",
    "Dižkoki un citi vērtīgie koki",
    "Ozola publiski pieejamie koku ieraksti. Ne katrs reģistrētais koks ir dižkoks; juridisko statusu pārbaudiet avotā.",
    4,
    "aizsargajamie-koki",
  ),
  forestStands: {
    label: "Meža nogabali",
    maxzoom: 19,
    group: "Daba un mežs",
    inspectable: true,
    minzoom: 4,
    description:
      "VMD inventarizēto meža zemju nogabali (INSPIRE). Šis avots nesatur koku vecumu, sugu sastāvu vai visus ciršanas ierobežojumus.",
    sourceUrl: "https://data.gov.lv/dati/dataset/mea-zemes-inspire-wms",
    attribution: "VMD / INSPIRE · CC0",
    tileUrl: "/api/v1/map/context/forestStands/{z}/{x}/{y}.png?v=1",
    legendUrl: gatewayLegend("forestStands"),
  },
};
export type NatureOverlayKind = keyof typeof NATURE_OVERLAYS;

export async function inspectNature(
  kind: NatureOverlayKind,
  lng: number,
  lat: number,
  signal: AbortSignal,
): Promise<OverlayInspection> {
  if (
    !Number.isFinite(lng) ||
    !Number.isFinite(lat) ||
    lng < 20.8 ||
    lng > 28.4 ||
    lat < 55.5 ||
    lat > 58.2
  )
    throw new Error("Nederīgas koordinātas");
  if (kind !== "forestStands") {
    const response = await fetch(
      `/api/v1/map/nature/${kind}/inspect?${new URLSearchParams({ lng: String(lng), lat: String(lat) })}`,
      { signal },
    );
    if (!response.ok) throw new Error("DAP dati pašlaik nav pieejami");
    return response.json();
  }
  const data = (await gatewayInfo(
    kind,
    lng,
    lat,
    signal,
    "VMD dati pašlaik nav pieejami",
  )) as { features?: unknown };
  if (!Array.isArray(data.features)) throw new Error("Nederīga VMD atbilde");
  return {
    limited: data.features.length > 6,
    items: data.features
      .slice(0, 6)
      .map(
        (
          f: { id?: string; properties?: Record<string, unknown> },
          index: number,
        ) => {
          const p = f.properties ?? {};
          const facts: { label: string; value: string }[] = [];
          if (typeof p.id_inspid === "string")
            facts.push({
              label: "Nogabala ID",
              value: p.id_inspid.slice(0, 200),
            });
          if (typeof p.area === "number" && Number.isFinite(p.area))
            facts.push({
              label: "Platība",
              value: `${new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 2 }).format(p.area / 10000)} ha`,
            });
          if (typeof p.id_versionid === "string")
            facts.push({
              label: "Avota versija",
              value: p.id_versionid.slice(0, 80),
            });
          if (typeof p.class_label === "string")
            facts.push({
              label: "Avota zemes seguma klase",
              value: p.class_label.slice(0, 200),
            });
          return {
            id: String(f.id ?? `forest-${index}`),
            title: "Meža nogabals",
            facts,
          };
        },
      ),
  };
}
