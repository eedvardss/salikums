/** The wording of published contract documents: their amounts, fields and links. */
import { date, money, number } from "./format.ts";
import type { ContractEvent, ProcurementOccurrence } from "./procurement.ts";

/** A label and its value; a fact without a value is not shown. */
export type TextFact = [string, string | null | undefined];

export const contractHref = (item: ProcurementOccurrence) =>
  `/procurement/contracts/${encodeURIComponent(item.history_reference || item.id)}`;

/** The current amount; null when the document names none. */
export function contractAmount(item: ProcurementOccurrence) {
  if (item.amount == null) return null;
  return item.currency
    ? money(item.amount, item.currency)
    : number(item.amount);
}

/** What stands beside a known amount. */
export const contractAmountNote = (item: ProcurementOccurrence) =>
  item.currency ? "aktuālā summa" : "valūta nav norādīta";

const lot = (item: Pick<ContractEvent, "lot_number" | "lot_title">) =>
  [item.lot_number, item.lot_title].filter(Boolean).join(" · ");

/** Every published field of a contract document. */
export function contractFacts(item: ProcurementOccurrence): TextFact[] {
  return [
    ["Dokuments", item.document_kind],
    ["Dokumenta ID", item.document_id],
    ["Saistītais dokuments", item.related_document_id],
    ["Iepirkuma numurs", item.procurement_identifier],
    ["Iepirkuma ID", item.procurement_id],
    ["Daļa", lot(item)],
    ["Parakstīts", item.signed_on && date(item.signed_on)],
    ["Publicēts", item.published_on && date(item.published_on)],
    [
      "Izpildes periods",
      [item.starts_on, item.ends_on]
        .filter(Boolean)
        .map((day) => date(day))
        .join(" – "),
    ],
    [
      "Sākotnējā summa",
      item.initial_amount != null && item.initial_currency
        ? money(item.initial_amount, item.initial_currency)
        : null,
    ],
    ["Avota fails", item.source_file],
    ["Avota ieraksts", item.source_id],
  ];
}

/** An amount in a document's history, where a missing currency is said aloud. */
export function documentAmount(amount: number | null, currency: string | null) {
  return amount == null
    ? "Nav norādīta"
    : currency
      ? money(amount, currency)
      : `${number(amount, 2)} · valūta nav norādīta`;
}

/** The fields behind "Detaļas" of one document in a procurement's history. */
export function contractEventFacts(item: ContractEvent): TextFact[] {
  return [
    ["Dokumenta ID", item.document_id],
    ["Saistītais ID", item.related_document_id],
    ["Iepirkuma ID", item.procurement_id],
    ["Daļa", lot(item)],
    ["Parakstīts", item.signed_on && date(item.signed_on)],
    ["Publicēts", item.published_on && date(item.published_on)],
    ["Izpilde no", item.starts_on && date(item.starts_on)],
    ["Izpilde līdz", item.ends_on && date(item.ends_on)],
    [
      "Sākotnējā summa",
      item.initial_amount != null
        ? documentAmount(item.initial_amount, item.initial_currency)
        : null,
    ],
  ];
}

/** "ID 12 · saistīts ar 7": the document and the one it changes. */
export const contractEventId = (item: ContractEvent) =>
  `ID ${item.document_id || "nav norādīts"}${
    item.related_document_id && item.related_document_id !== item.document_id
      ? ` · saistīts ar ${item.related_document_id}`
      : ""
  }`;

/** What the contract list covers and why one document may have two records. */
export const contractCoverage = (coverageNote: string | undefined) =>
  `${
    coverageNote ||
    "Šis katalogs rāda importētos līgumu dokumentus, nevis atvērtus iepirkuma konkursus."
  } EIS publicē ierakstu katrai darījuma pusei; ja abas puses ir UR kopijā, blakus esošie ieraksti par vienu dokumentu parādīti vienā rindā.`;
