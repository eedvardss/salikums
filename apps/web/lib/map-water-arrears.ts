import type { OverlayInspection } from "./map-overlays";

/**
 * Historical Rīgas ūdens building arrears: one complete official report,
 * imported by hand and dated by the report itself. Not a live balance; an
 * absent building is unknown, never 0 €; ambiguous addresses are not drawn.
 */
export const WATER_ARREARS_KIND = "waterArrears";
const PROVIDER = "SIA “Rīgas ūdens”";
const NAME = "Ūdens maksājumu parādi";
export const FIXTURE_LABEL = "TESTA DATI";

export const WATER_ARREARS_CAVEAT =
  "Vēsturisks SIA “Rīgas ūdens” publicēts pārskats par daudzdzīvokļu māju parādiem par ūdenssaimniecības pakalpojumiem norādītajā datumā, nevis pašreizējais atlikums. Summa ir visas mājas kopējais parāds, nevis konkrēta dzīvokļa, iedzīvotāja vai adresē reģistrēta uzņēmuma parāds. Ēka, kuras pārskatā nav, ir nezināma, nevis 0 €. Adreses, kuras nevar viennozīmīgi piesaistīt vienai ēkai, kartē nav rādītas.";

export const WATER_ARREARS_LAYERS = {
  [WATER_ARREARS_KIND]: {
    type: "geojson" as const,
    dataScope: "national" as const,
    label: `${NAME} (vēsturisks pārskats)`,
    group: "Mājokļa izmaksas",
    minzoom: 0,
    dataUrl: "/api/v1/map/utilities/water-arrears.geojson",
    color: "#2f6f8f",
    sourceUrl: "https://www.rigasudens.lv/",
    attribution: "SIA “Rīgas ūdens” · VZD adrešu reģistrs CC BY 4.0",
    description: WATER_ARREARS_CAVEAT,
  },
};
export const isWaterArrearsLayer = (kind: string) =>
  kind === WATER_ARREARS_KIND;

export type WaterArrearsStatistics = {
  total_rows: number;
  parsed_buildings: number;
  matched_exact: number;
  matched_key: number;
  ambiguous: number;
  unmatched: number;
  excluded_duplicate_rows: number;
  excluded_duplicate_buildings: number;
  outside_riga_rows: number;
  non_positive_rows: number;
  sum_matched_eur: number;
};
export type WaterArrearsMetadata =
  | {
      available: true;
      provider: string;
      kind: "reported-debt" | "repayment-agreement";
      asOf: string;
      sourceUrl: string;
      fixture: boolean;
      importedAt: string;
      statistics: WaterArrearsStatistics;
    }
  | { available: false; reason: string };

/** "2026-05-05" → "05.05.2026"; anything else → "". */
export function asOfLabel(value: unknown) {
  const match =
    typeof value === "string" && /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  return match ? `${match[3]}.${match[2]}.${match[1]}` : "";
}

const count = new Intl.NumberFormat("lv-LV");
const money = new Intl.NumberFormat("lv-LV", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
export const formatEur = (value: number) => `${money.format(value)} €`;

/** The layer name carries the report's own date, and says so when it is test data. */
export function waterArrearsLabel(metadata?: WaterArrearsMetadata) {
  if (!metadata?.available)
    return WATER_ARREARS_LAYERS[WATER_ARREARS_KIND].label;
  const label = `${NAME} (ziņoti uz ${asOfLabel(metadata.asOf)})`;
  return metadata.fixture ? `${FIXTURE_LABEL} · ${label}` : label;
}

/** One line under the legend: what is drawn and what is deliberately left out. */
export function waterArrearsSummary(metadata?: WaterArrearsMetadata) {
  if (!metadata) return "";
  if (!metadata.available)
    return metadata.reason === "not-approved"
      ? "Šajā vietnē pārskats netiek publicēts. Tukša karte nenozīmē 0 € parādu."
      : "Pārskata dati nav ielādēti. Tukša karte nenozīmē 0 € parādu.";
  const s = metadata.statistics;
  const shown = s.matched_exact + s.matched_key;
  const hidden = s.ambiguous + s.unmatched + s.excluded_duplicate_buildings;
  return [
    `${count.format(shown)} ${shown % 10 === 1 && shown % 100 !== 11 ? "ēka" : "ēkas"} kartē`,
    hidden ? `${count.format(hidden)} nepiesaistītas adreses nav rādītas` : "",
  ]
    .filter(Boolean)
    .join(" · ");
}

const text = (value: unknown) =>
  typeof value === "string" && value.trim() ? value.trim() : "";

/** Popup facts for one building; a missing value stays missing. */
export function waterArrearsInspection(
  p: Record<string, unknown>,
): OverlayInspection {
  const amount = Number(p.amount);
  const repayment = p.reportKind === "repayment-agreement";
  const date = asOfLabel(p.asOf);
  const facts = [
    { label: "Adrese", value: text(p.address) },
    {
      label: "Adrese pārskatā",
      value:
        text(p.reportAddress) !== text(p.address) ? text(p.reportAddress) : "",
    },
    {
      label: repayment ? "Vienošanās atlikums" : "Ēkas kopējais parāds",
      value: Number.isFinite(amount) ? `${money.format(amount)} EUR` : "",
    },
    { label: "Stāvoklis uz", value: date },
    { label: "Avots", value: `${PROVIDER} publicētais pārskats` },
    {
      label: "Piezīme",
      value:
        "Vēsturisks pārskats, nevis pašreizējais atlikums. Visas mājas kopsumma, nevis iedzīvotāja parāds.",
    },
  ].filter((fact) => fact.value);
  if (p.fixture === true)
    facts.unshift({
      label: FIXTURE_LABEL,
      value: "Sintētiski izstrādes dati, nevis Rīgas ūdens pārskats.",
    });
  const title = `${Number.isFinite(amount) ? formatEur(amount) : "Summa nav zināma"} · ${repayment ? "vienošanās atlikums" : "ūdens parāds"} uz ${date}`;
  return {
    items: [
      {
        id: String(p.id),
        title: p.fixture === true ? `${FIXTURE_LABEL} · ${title}` : title,
        facts,
        url: text(p.sourceUrl) || undefined,
      },
    ],
    limited: false,
  };
}

export type HistoricalRecord = {
  kind: "reported-debt" | "repayment-agreement";
  amount: number;
  asOf: string;
  sourceUrl: string;
  address: string;
  reportAddress: string;
  repaymentDelayed?: boolean;
};
export type HistoricalWaterArrears = {
  status: "listed" | "not-listed" | "not-attributable";
  reason?: string;
  provider: string;
  asOf: string;
  sourceUrl: string;
  fixture: boolean;
  records: HistoricalRecord[];
};
export type HistoricalLine = {
  id: string;
  headline: string;
  caption: string;
  record?: HistoricalRecord;
};

/**
 * Place-panel lines: each listed amount, or an explicit "not in this report"
 * that is unknown and not 0 €. Outside Rīga and non-building addresses say nothing.
 */
export function historicalArrearsLines(
  history?: HistoricalWaterArrears | null,
): HistoricalLine[] {
  if (!history) return [];
  const test = history.fixture ? ` · ${FIXTURE_LABEL}` : "";
  const report = `Rīgas ūdens pārskats uz ${asOfLabel(history.asOf)}${test}`;
  const lines: HistoricalLine[] = history.records.map((record) => ({
    id: `${record.kind}-${record.sourceUrl}`,
    headline: formatEur(record.amount),
    caption: `${record.kind === "repayment-agreement" ? "Vienošanās atlikums" : "Ēkas ūdens parāds"} · vēsturisks ${report}`,
    record,
  }));
  if (history.status === "not-listed")
    lines.unshift({
      id: "not-listed",
      headline: "Nav šajā pārskatā — nezināms, nevis 0 €",
      caption: `Ūdens parādi · ${report}`,
    });
  if (
    history.status === "not-attributable" &&
    (history.reason === "ambiguous" || history.reason === "unmatched")
  )
    lines.push({
      id: "not-attributable",
      headline: "Nevar droši piesaistīt šai ēkai",
      caption: `Ūdens parādi · ${report}`,
    });
  return lines;
}
