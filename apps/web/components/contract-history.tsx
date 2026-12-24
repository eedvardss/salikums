"use client";

import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import type {
  ContractEvent,
  ContractHistory,
  ProcurementCompany,
} from "@shared/lib/procurement";
import {
  contractEventFacts,
  contractEventId,
  documentAmount,
} from "@shared/lib/contracts";
import { knownFacts } from "@shared/lib/text-facts";
import { date, number } from "@shared/lib/format";
import ScrollResults from "@shared/components/scroll-results";
import SourceOccurrences from "@shared/components/procurement/source-occurrences";
import { useShownRows } from "@shared/components/use-shown-rows";
import styles from "./contract-history.module.css";

function Company({ company }: { company: ProcurementCompany | null }) {
  return company ? (
    <Link href={`/company/${company.registration_number}`}>{company.name}</Link>
  ) : (
    <span>Nav pārbaudīts UR kopijā</span>
  );
}
function HistoryEvent({ item }: { item: ContractEvent }) {
  const facts = knownFacts(contractEventFacts(item));
  return (
    <li className={styles.event}>
      <div className={styles.eventBody}>
        <div className={styles.eventHeading}>
          <strong>{item.document_kind || "Līguma dokuments"}</strong>
          <span>
            {item.published_on
              ? `${date(item.published_on)} · publicēts`
              : item.signed_on
                ? `${date(item.signed_on)} · parakstīts`
                : "Datums nav norādīts"}
          </span>
        </div>
        {item.title && <p className={styles.subject}>{item.title}</p>}
        <p className={styles.identity}>{contractEventId(item)}</p>
        <details className={styles.details}>
          <summary>
            Detaļas un {number(item.source_occurrences.length)} avota ieraksti
          </summary>
          <dl>
            {facts.map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
          <SourceOccurrences
            occurrences={item.source_occurrences}
            className={styles.occurrences}
          />
        </details>
      </div>
      <div className={styles.amount}>
        <strong>{documentAmount(item.amount, item.currency)}</strong>
        <span>Dokumentā norādītā summa</span>
        <div className={styles.links}>
          <a href={item.source_url} target="_blank" rel="noreferrer">
            EIS ↗
          </a>
          {item.iub_url && (
            <a href={item.iub_url} target="_blank" rel="noreferrer">
              IUB ↗
            </a>
          )}
        </div>
      </div>
    </li>
  );
}

export default function ContractHistoryView({
  initial,
}: {
  initial: ContractHistory;
}) {
  const { shown, hasMore, loadMore } = useShownRows(initial.events, [
    initial.reference,
  ]);
  const anchor = initial.anchor;
  return (
    <main id="main" className={`browse-page ${styles.page}`}>
      <Link
        className="browse-back"
        href={`/procurement?company=${anchor.company.registration_number}`}
      >
        <ArrowLeft size={15} /> Līgumu dokumenti
      </Link>
      <p className={styles.kicker}>
        Iepirkuma dokumentu vēsture
        {anchor.procurement_identifier
          ? ` · ${anchor.procurement_identifier}`
          : ""}
        {anchor.lot_number ? ` · ${anchor.lot_number}. daļa` : ""}
      </p>
      <h1>{anchor.lot_title || anchor.title || "Iepirkuma dokuments"}</h1>
      <div className={styles.parties}>
        <div>
          <span>Pasūtītājs</span>
          <Company company={anchor.buyer} />
        </div>
        <div>
          <span>Piegādātājs</span>
          <Company company={anchor.supplier} />
        </div>
      </div>
      <div className={styles.counts}>
        <span>{number(initial.document_count)} dokumentu ID</span>
        <span>{number(initial.state_count)} publicēti stāvokļi</span>
        <span>
          {number(initial.source_occurrence_count)} avota un lomu ieraksti
        </span>
      </div>
      {initial.warnings.map((warning) => (
        <p key={warning} className={styles.warning}>
          {warning}
        </p>
      ))}
      <ScrollResults
        label="Saistīto iepirkuma dokumentu vēsture"
        resetKey={initial.reference}
        hasMore={hasMore}
        onLoadMore={loadMore}
        className={styles.scroll}
      >
        <ol className={styles.events}>
          {shown.map((item) => (
            <HistoryEvent item={item} key={item.id} />
          ))}
        </ol>
      </ScrollResults>
      <p className={styles.note}>
        Dokumentu summas nesummējam: tās neparāda faktiski saņemtos maksājumus.
      </p>
      <details className={styles.sources}>
        <summary>Kā dokumenti ir saistīti</summary>
        <p>{initial.coverage_note}</p>
        <p>
          Vietējā avota kopija: {date(initial.snapshot_at)}.{" "}
          <a href={initial.source_url} target="_blank" rel="noreferrer">
            IUB / EIS atvērtie dati ↗
          </a>
        </p>
      </details>
    </main>
  );
}
