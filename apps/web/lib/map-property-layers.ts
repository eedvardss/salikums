import { formatDate } from "./map-format";

const propertyLayer = (
  kind: string,
  label: string,
  group: "Būvniecība" | "Darījumi",
  color: string,
  dataset: string,
  description: string,
) => ({
  type: "geojson" as const,
  label,
  description,
  dataUrl: `/api/v1/map/property-points/${kind}`,
  minzoom: 4,
  color,
  group,
  sourceUrl: `https://data.gov.lv/dati/dataset/${dataset}`,
  // Building cases come from BIS; transactions from the VZD register.
  attribution: group === "Būvniecība" ? "BIS / BVKB · CC0" : "VZD · CC BY 4.0",
});

/** CC0 BIS source verified 2026-10-01; points are cases, not proof of active works. */
export const PROPERTY_OVERLAYS = {
  newBuildings: propertyLayer(
    "newBuildings",
    "Jaunbūvju lietas",
    "Būvniecība",
    "#426d78",
    "bis_04lylzfvt9f25h4divvcfq",
    "BIS jaunbūvju lietas ar avotā norādītām koordinātēm. Ietver arī senākas lietas; neapliecina pašreiz notiekošus būvdarbus.",
  ),
  reconstruction: propertyLayer(
    "reconstruction",
    "Pārbūves lietas",
    "Būvniecība",
    "#547b71",
    "bis_tln9s3hrpjlnucmjip9r3g",
    "BIS objekti ar būvniecības veidu Pārbūve. Ietver arī senākas lietas; neapliecina pašreiz notiekošus būvdarbus.",
  ),
  demolition: propertyLayer(
    "demolition",
    "Nojaukšanas lietas",
    "Būvniecība",
    "#94655f",
    "bis_tln9s3hrpjlnucmjip9r3g",
    "BIS objekti ar būvniecības veidu Nojaukšana. Lietas esība neapliecina, ka ēka jau nojaukta.",
  ),
  apartmentTransactions: propertyLayer(
    "apartmentTransactions",
    "Dzīvokļu darījumi",
    "Darījumi",
    "#6e657e",
    "darijumi-ar-telpu-grupam",
    "VZD reģistrēti dzīvokļu pirkuma darījumi; punkts norāda ēkas centroīdu. Summa attiecas uz visu darījumu, arī ja tam ir vairāki objekti vai domājamās daļas.",
  ),
  landTransactions: propertyLayer(
    "landTransactions",
    "Zemes darījumi",
    "Darījumi",
    "#216958",
    "darijumi-ar-zemes-vienibam",
    "VZD reģistrēti zemes pirkuma darījumi; punkts norāda zemes vienības centru. Summa attiecas uz visu darījumu, arī ja tam ir vairāki objekti vai domājamās daļas.",
  ),
  houseTransactions: propertyLayer(
    "houseTransactions",
    "Zemes un ēku darījumi",
    "Darījumi",
    "#61766b",
    "darijumi-ar-zemes-vienibam-un-buvem",
    "VZD darījumi ar zemi un būvēm; ietver arī nedzīvojamās ēkas. Summa attiecas uz visu darījumu, arī ja tam ir vairāki objekti vai domājamās daļas.",
  ),
};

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
    if (key === "transactionDate" || key === "sourceUpdatedAt")
      value = formatDate(value);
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
