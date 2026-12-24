import Link from "next/link";
import {
  contractAmount,
  contractAmountNote,
  contractFacts,
  contractHref,
} from "@shared/lib/contracts";
import {
  contractParties,
  type ProcurementCompany,
  type ProcurementOccurrence,
} from "@shared/lib/procurement";
import { LedgerRow, RowValue } from "../ledger/ledger";

export const contractLinks = (item: ProcurementOccurrence) => [
  { href: item.source_url, label: "EIS avots" },
  { href: item.iub_url, label: "IUB publikācija" },
];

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
        <RowValue note={contractAmountNote(item)} missing="Summa nav norādīta">
          {contractAmount(item)}
        </RowValue>
      }
      details={{ facts: contractFacts(item), links: contractLinks(item) }}
      rowProps={rowProps}
    />
  );
}

export function PartyLink({ company }: { company: ProcurementCompany | null }) {
  return company ? (
    <Link href={`/company/${company.registration_number}`}>{company.name}</Link>
  ) : (
    <>nav UR kopijā</>
  );
}
