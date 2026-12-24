"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowUpRight } from "lucide-react";
import {
  contractAmount,
  contractAmountNote,
  contractFacts,
  contractHref,
} from "@shared/lib/contracts";
import { knownFacts } from "@shared/lib/text-facts";
import {
  contractParties,
  type ProcurementCompany,
  type ProcurementOccurrence,
} from "@shared/lib/procurement";
import ledger from "./ledger.module.css";

/** One published contract document: title, both parties, amount and details. */
export default function ContractRow({ item }: { item: ProcurementOccurrence }) {
  const [expanded, setExpanded] = useState(false);
  const { buyer, supplier } = contractParties(item);
  return (
    <li className={`${ledger.row} ${ledger.noWhen}`}>
      <div className={ledger.what}>
        <a
          href={item.source_url}
          target="_blank"
          rel="noreferrer"
          className={ledger.title}
        >
          {item.title || "Iepirkuma dokuments"}
          <ArrowUpRight size={13} aria-label="(atveras EIS)" />
        </a>
        <div className={ledger.meta}>
          <span>
            <span className={ledger.quiet}>Pasūtītājs </span>
            <PartyLink company={buyer} />
          </span>
          <span>
            <span className={ledger.quiet}>Piegādātājs </span>
            <PartyLink company={supplier} />
          </span>
        </div>
        <div className={ledger.meta}>
          {item.document_kind && (
            <span className={ledger.quiet}>{item.document_kind}</span>
          )}
          {item.procurement_identifier && (
            <span className={ledger.quiet}>{item.procurement_identifier}</span>
          )}
          {item.lot_number && (
            <span className={ledger.quiet}>{item.lot_number}. daļa</span>
          )}
          <span className={ledger.actions}>
            <Link href={contractHref(item)}>Dokumentu vēsture</Link>
            <button
              type="button"
              aria-expanded={expanded}
              aria-controls={`record-${item.id}`}
              onClick={() => setExpanded((value) => !value)}
            >
              {expanded ? "Aizvērt detaļas" : "Detaļas"}
            </button>
          </span>
        </div>
        {expanded && (
          <div id={`record-${item.id}`} className={ledger.details}>
            <dl>
              {knownFacts(contractFacts(item))
                .filter(([label]) => !shownInRow.includes(label))
                .map(([label, value]) => (
                  <div key={label}>
                    <dt>{label}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
            </dl>
            <div className={ledger.actions}>
              <a href={item.source_url} target="_blank" rel="noreferrer">
                EIS avots <ArrowUpRight size={12} aria-hidden="true" />
              </a>
              {item.iub_url && (
                <a href={item.iub_url} target="_blank" rel="noreferrer">
                  IUB publikācija <ArrowUpRight size={12} aria-hidden="true" />
                </a>
              )}
            </div>
          </div>
        )}
      </div>
      <div
        className={`${ledger.value} ${item.amount == null ? ledger.none : ""}`}
      >
        {item.amount == null ? (
          "Summa nav norādīta"
        ) : (
          <>
            {contractAmount(item)}
            <small>{contractAmountNote(item)}</small>
          </>
        )}
      </div>
    </li>
  );
}

/** Already in the row itself or in its day's heading. */
const shownInRow = ["Iepirkuma numurs", "Publicēts"];

function PartyLink({ company }: { company: ProcurementCompany | null }) {
  return company ? (
    <Link href={`/company/${company.registration_number}`}>{company.name}</Link>
  ) : (
    <span className={ledger.quiet}>nav UR kopijā</span>
  );
}
