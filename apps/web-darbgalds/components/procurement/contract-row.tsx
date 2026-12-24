import Link from "next/link";
import { date, money, number } from "@shared/lib/format";
import {
  contractParties,
  type ProcurementCompany,
  type ProcurementOccurrence,
} from "@shared/lib/procurement";
import type { Fact } from "../facts";
import { LedgerRow, RowValue } from "../ledger/ledger";

export const contractHref = (item: ProcurementOccurrence) =>
  `/procurement/contracts/${encodeURIComponent(item.history_reference || item.id)}`;

export const contractLinks = (item: ProcurementOccurrence) => [
  { href: item.source_url, label: "EIS avots" },
  { href: item.iub_url, label: "IUB publikācija" },
];

export function contractAmount(item: ProcurementOccurrence) {
  if (item.amount == null) return null;
  return item.currency
    ? money(item.amount, item.currency)
    : number(item.amount);
}

/** One published contract document: title, both parties and the amount. */
export default function ContractRow({
  item,
  rowProps,
}: {
  item: ProcurementOccurrence;
  rowProps: object;
}) {
  const { buyer, supplier } = contractParties(item);
  return (
    <LedgerRow
      title={item.title || "Iepirkuma dokuments"}
      href={contractHref(item)}
      meta={
        <>
          <span>
            Pasūtītājs <PartyLink company={buyer} />
          </span>
          <span>
            Piegādātājs <PartyLink company={supplier} />
          </span>
          {item.document_kind && <span>{item.document_kind}</span>}
          {item.lot_number && <span>{item.lot_number}. daļa</span>}
        </>
      }
      value={
        <RowValue
          note={item.currency ? "aktuālā summa" : "valūta nav norādīta"}
          missing="Summa nav norādīta"
        >
          {contractAmount(item)}
        </RowValue>
      }
      details={{ facts: contractFacts(item), links: contractLinks(item) }}
      rowProps={rowProps}
    />
  );
}

/** The published fields of the document. */
export function contractFacts(item: ProcurementOccurrence): Fact[] {
  return [
    ["Dokuments", item.document_kind],
    ["Dokumenta ID", item.document_id],
    ["Saistītais dokuments", item.related_document_id],
    ["Iepirkuma numurs", item.procurement_identifier],
    ["Iepirkuma ID", item.procurement_id],
    ["Daļa", [item.lot_number, item.lot_title].filter(Boolean).join(" · ")],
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

export function PartyLink({ company }: { company: ProcurementCompany | null }) {
  return company ? (
    <Link href={`/company/${company.registration_number}`}>{company.name}</Link>
  ) : (
    <>nav UR kopijā</>
  );
}
