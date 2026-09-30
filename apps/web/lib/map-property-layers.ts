/** CC0 BIS source verified 2026-10-01; points are cases, not proof of active works. */
export const PROPERTY_OVERLAYS = {
  newBuildings: {
    type: "geojson" as const,
    label: "Jaunbūvju lietas",
    description:
      "BIS jaunbūvju lietas ar avotā norādītām koordinātēm. Ietver arī senākas lietas; neapliecina pašreiz notiekošus būvdarbus.",
    dataUrl: "/api/v1/map/property-layers/newBuildings",
    minzoom: 12,
    color: "#2563a6",
    group: "Būvniecība",
    sourceUrl: "https://data.gov.lv/dati/dataset/bis_04lylzfvt9f25h4divvcfq",
    attribution: "BIS / BVKB · CC0",
  },
  reconstruction: {
    type: "geojson" as const,
    label: "Pārbūves lietas",
    description:
      "BIS objekti ar būvniecības veidu Pārbūve. Ietver arī senākas lietas; neapliecina pašreiz notiekošus būvdarbus.",
    dataUrl: "/api/v1/map/property-layers/reconstruction",
    minzoom: 12,
    color: "#087e80",
    group: "Būvniecība",
    sourceUrl: "https://data.gov.lv/dati/dataset/bis_tln9s3hrpjlnucmjip9r3g",
    attribution: "BIS / BVKB · CC0",
  },
  demolition: {
    type: "geojson" as const,
    label: "Nojaukšanas lietas",
    description:
      "BIS objekti ar būvniecības veidu Nojaukšana. Lietas esība neapliecina, ka ēka jau nojaukta.",
    dataUrl: "/api/v1/map/property-layers/demolition",
    minzoom: 12,
    color: "#bc4242",
    group: "Būvniecība",
    sourceUrl: "https://data.gov.lv/dati/dataset/bis_tln9s3hrpjlnucmjip9r3g",
    attribution: "BIS / BVKB · CC0",
  },
  apartmentTransactions: {
    type: "geojson" as const,
    label: "Dzīvokļu darījumi",
    description:
      "VZD reģistrēti dzīvokļu pirkuma darījumi; punkts norāda ēkas centroīdu. Parāda jaunākos redzamajā apgabalā. Summa attiecas uz visu darījumu, arī ja tam ir vairāki objekti vai domājamās daļas.",
    dataUrl: "/api/v1/map/property-layers/apartmentTransactions",
    minzoom: 12,
    color: "#7d39a2",
    group: "Darījumi",
    sourceUrl: "https://data.gov.lv/dati/dataset/darijumi-ar-telpu-grupam",
    attribution: "VZD · CC BY 4.0",
  },
  landTransactions: {
    type: "geojson" as const,
    label: "Zemes darījumi",
    description:
      "VZD reģistrēti zemes pirkuma darījumi; punkts norāda zemes vienības centru. Parāda jaunākos redzamajā apgabalā. Summa attiecas uz visu darījumu, arī ja tam ir vairāki objekti vai domājamās daļas.",
    dataUrl: "/api/v1/map/property-layers/landTransactions",
    minzoom: 12,
    color: "#99600a",
    group: "Darījumi",
    sourceUrl: "https://data.gov.lv/dati/dataset/darijumi-ar-zemes-vienibam",
    attribution: "VZD · CC BY 4.0",
  },
  houseTransactions: {
    type: "geojson" as const,
    label: "Zemes un ēku darījumi",
    description:
      "VZD darījumi ar zemi un būvēm; ietver arī nedzīvojamās ēkas. Parāda jaunākos redzamajā apgabalā. Summa attiecas uz visu darījumu, arī ja tam ir vairāki objekti vai domājamās daļas.",
    dataUrl: "/api/v1/map/property-layers/houseTransactions",
    minzoom: 12,
    color: "#bf551c",
    group: "Darījumi",
    sourceUrl:
      "https://data.gov.lv/dati/dataset/darijumi-ar-zemes-vienibam-un-buvem",
    attribution: "VZD · CC BY 4.0",
  },
};
export type PropertyOverlayKind = keyof typeof PROPERTY_OVERLAYS;

/** MapLibre keeps these properties as primitive values; never render arbitrary source fields. */
export function propertyFeatureInspection(properties: Record<string, unknown>) {
  const text = (value: unknown) =>
    typeof value === "string" || typeof value === "number"
      ? String(value).trim().slice(0, 500)
      : "";
  const facts = (
    [
      ["BIS lieta", "caseNumber"],
      ["Adrese", "address"],
      ["Kadastra apzīmējums", "cadastralDesignation"],
      ["Plānotais lietošanas veids", "plannedUse"],
      ["Būvniecības veids", "constructionType"],
      ["Darījuma ID", "transactionId"],
      ["Darījuma datums", "transactionDate"],
      ["Visa darījuma summa, EUR", "transactionAmount"],
      ["Summas tvērums", "amountScope"],
    ] as const
  ).flatMap(([label, key]) => {
    let value = text(properties[key]);
    if (key === "transactionDate" && /^\d{4}-\d{2}-\d{2}/.test(value)) {
      const [year, month, day] = value.slice(0, 10).split("-");
      value = `${day}.${month}.${year}.`;
    }
    if (
      key === "transactionAmount" &&
      value &&
      Number.isFinite(Number(value))
    ) {
      value = new Intl.NumberFormat("lv-LV", {
        maximumFractionDigits: 2,
      }).format(Number(value));
    }
    return value ? [{ label, value }] : [];
  });
  return {
    items: [
      {
        id: text(properties.id) || text(properties.caseNumber) || "bis-object",
        title: text(properties.title) || "Būvniecības lieta",
        facts,
      },
    ],
    limited: false,
  };
}
