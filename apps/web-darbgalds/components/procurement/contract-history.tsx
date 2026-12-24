"use client";

import Link from "next/link";
import type {
  ContractEvent,
  ContractHistory,
  ProcurementCompany,
} from "@shared/lib/procurement";
import { date, money, number } from "@shared/lib/format";
import Facts, { type Fact } from "../facts";
import ScrollResults from "../scroll-results";
import { useShownRows } from "@shared/components/use-shown-rows";
import PaneHeader from "../workbench/pane-header";
import { PaneNote } from "../workbench/pane-parts";
import RecordHeader from "../workbench/record-header";
import { ProcurementSections } from "../workbench/section-links";
import SideSection from "../workbench/side-section";
import Workbench from "../workbench/workbench";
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
  const facts: Fact[] = [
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
  ];
  return (
    <li className={styles.event}>
      <div className={styles.when}>
        {date(item.published_on || item.signed_on)}
        <small>
          {item.published_on
            ? "publicēts"
            : item.signed_on
              ? "parakstīts"
              : "datums nav norādīts"}
        </small>
      </div>
      <div>
        <h3>{item.document_kind || "Līguma dokuments"}</h3>
        {item.title && <p>{item.title}</p>}
        <p>
          ID {item.document_id || "nav norādīts"}
          {item.related_document_id &&
          item.related_document_id !== item.document_id
            ? ` · saistīts ar ${item.related_document_id}`
            : ""}
        </p>
        <p className={styles.links}>
          <a href={item.source_url} target="_blank" rel="noreferrer">
            EIS avots
          </a>
          {item.iub_url && (
            <a href={item.iub_url} target="_blank" rel="noreferrer">
              IUB publikācija
            </a>
          )}
        </p>
        <details className={styles.details}>
          <summary>
            Detaļas un {number(item.source_occurrences.length)} avota ieraksti
          </summary>
          <Facts facts={facts} />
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
        <small>dokumentā norādītā summa</small>
      </div>
    </li>
  );
}

/** One procurement's published contract documents, along a line of dates. */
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
    <Workbench
      railLabel="Sadaļas"
      workLabel="Dokumenti"
      sideLabel="Puses"
      lead={
        <RecordHeader
          title={anchor.lot_title || anchor.title || "Iepirkuma dokuments"}
          back={{
            href: `/procurement?company=${anchor.company.registration_number}`,
            label: "Līgumu dokumenti",
          }}
        >
          <span>Iepirkuma dokumentu vēsture</span>
          {anchor.procurement_identifier && (
            <span>{anchor.procurement_identifier}</span>
          )}
          {anchor.lot_number && <span>{anchor.lot_number}. daļa</span>}
        </RecordHeader>
      }
      rail={<ProcurementSections current={null} />}
      side={<HistoryFacts history={initial} />}
    >
      <PaneHeader
        level={2}
        title="Dokumenti pa datumiem"
        meta={`${number(initial.document_count)} dokumentu ID`}
      />
      {initial.warnings.map((warning) => (
        <PaneNote key={warning}>{warning}</PaneNote>
      ))}
      <ScrollResults
        flow
        label="Saistīto iepirkuma dokumentu vēsture"
        resetKey={initial.reference}
        hasMore={hasMore}
        onLoadMore={loadMore}
      >
        <ol className={styles.events}>
          {shown.map((item) => (
            <HistoryEvent item={item} key={item.id} />
          ))}
        </ol>
      </ScrollResults>
      <PaneNote>
        Dokumentu summas nesummējam: tās neparāda faktiski saņemtos maksājumus.
      </PaneNote>
    </Workbench>
  );
}

/** Who is involved, how much is published and how the documents are linked. */
function HistoryFacts({ history }: { history: ContractHistory }) {
  const { anchor } = history;
  return (
    <>
      <SideSection title="Puses un ieraksti">
        <Facts
          facts={[
            ["Pasūtītājs", <Company key="buyer" company={anchor.buyer} />],
            [
              "Piegādātājs",
              <Company key="supplier" company={anchor.supplier} />,
            ],
            ["Dokumentu ID", number(history.document_count)],
            ["Publicēti stāvokļi", number(history.state_count)],
            ["Avota un lomu ieraksti", number(history.source_occurrence_count)],
          ]}
        />
      </SideSection>
      <SideSection title="Kā dokumenti ir saistīti">
        <p>{history.coverage_note}</p>
        <p>
          Vietējā avota kopija: {date(history.snapshot_at)}{" "}
          <a href={history.source_url} target="_blank" rel="noreferrer">
            IUB / EIS atvērtie dati
          </a>
        </p>
      </SideSection>
    </>
  );
}
