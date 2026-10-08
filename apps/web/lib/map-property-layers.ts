/** CC0 BIS source verified 2026-10-01; points are cases, not proof of active works. */
export const PROPERTY_OVERLAYS = {
  newBuildings: {
    type: "geojson" as const,
    label: "Jaunbūvju lietas",
    description:
      "BIS jaunbūvju lietas ar avotā norādītām koordinātēm. Ietver arī senākas lietas; neapliecina pašreiz notiekošus būvdarbus.",
    dataUrl: "/api/v1/map/property-points/newBuildings",
    minzoom: 4,
    color: "#426d78",
    group: "Būvniecība",
    sourceUrl: "https://data.gov.lv/dati/dataset/bis_04lylzfvt9f25h4divvcfq",
    attribution: "BIS / BVKB · CC0",
  },
  reconstruction: {
    type: "geojson" as const,
    label: "Pārbūves lietas",
    description:
      "BIS objekti ar būvniecības veidu Pārbūve. Ietver arī senākas lietas; neapliecina pašreiz notiekošus būvdarbus.",
    dataUrl: "/api/v1/map/property-points/reconstruction",
    minzoom: 4,
    color: "#547b71",
    group: "Būvniecība",
    sourceUrl: "https://data.gov.lv/dati/dataset/bis_tln9s3hrpjlnucmjip9r3g",
    attribution: "BIS / BVKB · CC0",
  },
  demolition: {
    type: "geojson" as const,
    label: "Nojaukšanas lietas",
    description:
      "BIS objekti ar būvniecības veidu Nojaukšana. Lietas esība neapliecina, ka ēka jau nojaukta.",
    dataUrl: "/api/v1/map/property-points/demolition",
    minzoom: 4,
    color: "#94655f",
    group: "Būvniecība",
    sourceUrl: "https://data.gov.lv/dati/dataset/bis_tln9s3hrpjlnucmjip9r3g",
    attribution: "BIS / BVKB · CC0",
  },
  apartmentTransactions: {
    type: "geojson" as const,
    label: "Dzīvokļu darījumi",
    description:
      "VZD reģistrēti dzīvokļu pirkuma darījumi; punkts norāda ēkas centroīdu. Summa attiecas uz visu darījumu, arī ja tam ir vairāki objekti vai domājamās daļas.",
    dataUrl: "/api/v1/map/property-points/apartmentTransactions",
    minzoom: 4,
    color: "#6e657e",
    group: "Darījumi",
    sourceUrl: "https://data.gov.lv/dati/dataset/darijumi-ar-telpu-grupam",
    attribution: "VZD · CC BY 4.0",
  },
  landTransactions: {
    type: "geojson" as const,
    label: "Zemes darījumi",
    description:
      "VZD reģistrēti zemes pirkuma darījumi; punkts norāda zemes vienības centru. Summa attiecas uz visu darījumu, arī ja tam ir vairāki objekti vai domājamās daļas.",
    dataUrl: "/api/v1/map/property-points/landTransactions",
    minzoom: 4,
    color: "#216958",
    group: "Darījumi",
    sourceUrl: "https://data.gov.lv/dati/dataset/darijumi-ar-zemes-vienibam",
    attribution: "VZD · CC BY 4.0",
  },
  houseTransactions: {
    type: "geojson" as const,
    label: "Zemes un ēku darījumi",
    description:
      "VZD darījumi ar zemi un būvēm; ietver arī nedzīvojamās ēkas. Summa attiecas uz visu darījumu, arī ja tam ir vairāki objekti vai domājamās daļas.",
    dataUrl: "/api/v1/map/property-points/houseTransactions",
    minzoom: 4,
    color: "#61766b",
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
  const facts: { label: string; value: string }[] = (
    [
      ["Pakalpojuma sniedzējs", "provider"],
      ["Pakalpojuma teritorija", "territory"],
      ["Tarifs, EUR/MWh", "tariff"],
      ["Dati atjaunoti", "sourceUpdatedAt"],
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
    if (
      (key === "transactionDate" || key === "sourceUpdatedAt") &&
      /^\d{4}-\d{2}-\d{2}/.test(value)
    ) {
      const [year, month, day] = value.slice(0, 10).split("-");
      value = `${day}.${month}.${year}.`;
    }
    if (
      (key === "transactionAmount" || key === "tariff") &&
      value &&
      Number.isFinite(Number(value))
    ) {
      value = new Intl.NumberFormat("lv-LV", {
        maximumFractionDigits: 2,
      }).format(Number(value));
    }
    return value ? [{ label, value }] : [];
  });
  if (properties.scope === "service-area") {
    facts.push({
      label: "PVN",
      value:
        properties.vat === "excluded" ? "Nav iekļauts" : "Avotā nav precizēts",
    });
    facts.push({
      label: "Tarifa tvērums",
      value:
        "Pakalpojuma teritorija. Konkrētas ēkas pieslēgums nav apstiprināts.",
    });
  }
  return {
    items: [
      {
        id: text(properties.id) || text(properties.caseNumber) || "bis-object",
        title: text(properties.title) || "Būvniecības lieta",
        facts,
        ...(properties.scope === "service-area"
          ? { url: "https://www.sprk.gov.lv/lv/tarifi-9" }
          : {}),
      },
    ],
    limited: false,
  };
}
