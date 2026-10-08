import type { FillLayerSpecification } from "maplibre-gl";
import type { OverlayInspection } from "./map-overlays";

export const tariffAreaPaint: FillLayerSpecification["paint"] = {
  "fill-color": [
    "case",
    ["==", ["get", "hasTariff"], true],
    [
      "step",
      ["coalesce", ["get", "tariffMax"], 0],
      "#458971",
      70,
      "#90a665",
      90,
      "#ceb262",
      110,
      "#c58254",
      130,
      "#a45550",
    ],
    "#b7b8b0",
  ],
  "fill-opacity": [
    "interpolate",
    ["linear"],
    ["zoom"],
    6,
    ["case", ["==", ["get", "hasTariff"], true], 0.55, 0.12],
    15,
    ["case", ["==", ["get", "hasTariff"], true], 0.25, 0.04],
  ],
  "fill-outline-color": "rgba(255,255,255,0.65)",
};
const date = (value: unknown) => {
  const parts = String(value || "")
    .slice(0, 10)
    .split("-");
  return parts.length === 3 ? `${parts[2]}.${parts[1]}.${parts[0]}.` : "";
};
const number = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 2 });
export function tariffAreaInspection(
  p: Record<string, unknown>,
): OverlayInspection {
  let records: {
    id: string;
    provider: string;
    territory: string;
    tariff: number;
    vat: string;
  }[] = [];
  try {
    const value =
      typeof p.records === "string" ? JSON.parse(p.records) : p.records;
    if (Array.isArray(value)) records = value;
  } catch {
    /* unknown remains unknown */
  }
  const items: OverlayInspection["items"] = [
    {
      id: String(p.id),
      title: String(p.title),
      facts: [
        { label: "Teritorija", value: String(p.areaAddress || p.area) },
        { label: "SPRK publikācija", value: date(p.sourceUpdatedAt) },
        { label: "VZD robežu versija", value: date(p.boundaryUpdatedAt) },
        {
          label: "Tarifa tvērums",
          value: records.length
            ? "Šīs pilsētas vai pagasta apdzīvotajās vietās publicētie tarifi. Ēkas pieslēgums nav apstiprināts."
            : "Šai teritorijai nav droši piesaistītu tarifu datu. Tas nenozīmē, ka nav centralizētās apkures.",
        },
      ],
    },
  ];
  for (const r of records) {
    if (!Number.isFinite(r.tariff)) continue;
    items.push({
      id: r.id,
      title: `${number.format(r.tariff)} €/MWh · ${r.territory}`,
      facts: [
        { label: "Pakalpojuma sniedzējs", value: r.provider },
        {
          label: "PVN",
          value: r.vat === "excluded" ? "Nav iekļauts" : "Avotā nav precizēts",
        },
      ],
      url: "https://www.sprk.gov.lv/lv/tarifi-9",
    });
  }
  return { items, limited: false };
}
