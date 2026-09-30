"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowLeft } from "lucide-react";
import type {
  ContractEvent,
  ContractHistory,
  ProcurementCompany,
} from "@/lib/procurement";
import { date, money, number } from "@/lib/format";
import ScrollResults from "./scroll-results";
import styles from "./contract-history.module.css";

function Company({ company }: { company: ProcurementCompany | null }) {
  return company ? (
    <Link href={`/company/${company.registration_number}`}>{company.name}</Link>
  ) : (
    <span>Nav pārbaudīts UR kopijā</span>
  );
}
function documentAmount(amount: number | null, currency: string | null) {
  return amount == null
    ? "Nav norādīta"
    : currency
      ? money(amount, currency)
      : `${number(amount, 2)} · valūta nav norādīta`;
}
function HistoryEvent({ item }: { item: ContractEvent }) {
  const facts = [
    ["Dokumenta ID", item.document_id],
    ["Saistītais ID", item.related_document_id],
    ["Iepirkuma ID", item.procurement_id],
    ["Daļa", [item.lot_number, item.lot_title].filter(Boolean).join(" · ")],
    ["Parakstīts", item.signed_on ? date(item.signed_on) : null],
    ["Publicēts", item.published_on ? date(item.published_on) : null],
    ["Izpilde no", item.starts_on ? date(item.starts_on) : null],
    ["Izpilde līdz", item.ends_on ? date(item.ends_on) : null],
    [
      "Sākotnējā summa",
      item.initial_amount != null
        ? documentAmount(item.initial_amount, item.initial_currency)
        : null,
    ],
  ].filter(([, value]) => value);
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
        <p className={styles.identity}>
          ID {item.document_id || "nav norādīts"}
          {item.related_document_id &&
          item.related_document_id !== item.document_id
            ? ` · saistīts ar ${item.related_document_id}`
            : ""}
        </p>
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
          <ul className={styles.occurrences}>
            {item.source_occurrences.map((occurrence) => (
              <li key={occurrence.id}>
                <Link
                  href={`/company/${occurrence.company.registration_number}`}
                >
                  {occurrence.company.name}
                </Link>
                <span>
                  {occurrence.role === "buyer" ? "Pasūtītājs" : "Piegādātājs"} ·{" "}
                  {occurrence.source_id}
                </span>
                {occurrence.source_file && (
                  <span>{occurrence.source_file}</span>
                )}
              </li>
            ))}
          </ul>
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
  const [shown, setShown] = useState(10);
  useEffect(() => setShown(10), [initial.reference]);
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
        hasMore={shown < initial.events.length}
        onLoadMore={() => setShown((n) => n + 10)}
        className={styles.scroll}
      >
        <ol className={styles.events}>
          {initial.events.slice(0, shown).map((item) => (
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
