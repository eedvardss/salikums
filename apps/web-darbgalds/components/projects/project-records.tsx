"use client";
import Link from "next/link";
import { date, money, number } from "@shared/lib/format";
import type { FundingDetail } from "@shared/lib/funding";
import ScrollResults from "../scroll-results";
import SourceEntity from "@shared/components/source-entity";
import { PaneEmpty, PaneNote } from "../workbench/pane-parts";
import { RecordList, RecordRow } from "../workbench/record-list";
import table from "../workbench/table.module.css";
import type { ProjectRecordsState } from "@shared/components/projects/use-project-records";

const recordKinds = {
  payments: {
    none: "maksājumu",
    label: "Projekta maksājumi",
    note: "Maksājumi reģistrēti projektam; tie nenorāda katra partnera vai izpildītāja saņemto summu.",
  },
  contracts: {
    none: "līgumu",
    label: "Projekta iepirkumu līgumi",
    note: "Līgumu summas norādītas bez PVN un nav faktiskie maksājumi.",
  },
};

/** The project's published payments or contract records. */
export default function ProjectRecords({
  project,
  records,
}: {
  project: FundingDetail;
  records: ProjectRecordsState;
}) {
  const { tab, payments, contracts, loading } = records;
  const kind = recordKinds[tab];
  const { items, total } = records[tab];
  if (!total) return <PaneEmpty title={`Šajā avota kopijā ${kind.none} nav`} />;
  return (
    <>
      <PaneNote>{kind.note}</PaneNote>
      <ScrollResults
        flow
        label={kind.label}
        hasMore={records.hasMore}
        loading={loading}
        error={records.error}
        onLoadMore={records.loadMore}
        resetKey={`${project.id}:${tab}`}
      >
        {tab === "payments" ? (
          <PaymentsTable payments={payments.items} />
        ) : (
          <ContractList contracts={contracts.items} />
        )}
      </ScrollResults>
      {records.capped && (
        <PaneNote>
          Parādīti {number(items.length)} no {number(total)} ierakstiem. Pārējie
          ieraksti pieejami{" "}
          <a href={project.source_url} target="_blank" rel="noreferrer">
            datu avotā
          </a>
          .
        </PaneNote>
      )}
    </>
  );
}

function PaymentsTable({
  payments,
}: {
  payments: FundingDetail["payments"]["items"];
}) {
  return (
    <table className={table.table}>
      <thead>
        <tr>
          <th scope="col">Datums</th>
          <th scope="col" className={table.number}>
            Summa
          </th>
        </tr>
      </thead>
      <tbody>
        {payments.map((payment, index) => (
          <tr key={index}>
            <td>{date(payment.date)}</td>
            <td className={table.number}>{money(payment.amount, "EUR")}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

type Contract = FundingDetail["contracts"]["items"][number];

function ContractList({ contracts }: { contracts: Contract[] }) {
  return (
    <RecordList>
      {contracts.map((contract, index) => (
        <RecordRow
          key={index}
          title={contract.reference || "Iepirkuma līgums"}
          aside={
            <>
              {money(contract.amount, "EUR")}
              {contract.amount_scope === "project_share" &&
                " (uz projektu attiecināmā summa)"}
            </>
          }
        >
          <Contractor contract={contract} />
          <p>
            {contract.date
              ? `Lēmums publicēts ${date(contract.date)}`
              : "Lēmuma datums nav norādīts"}
            {contract.procedure ? ` · ${contract.procedure}` : ""}
          </p>
        </RecordRow>
      ))}
    </RecordList>
  );
}

function Contractor({ contract }: { contract: Contract }) {
  if (contract.contractor)
    return (
      <Link
        href={`/company/${contract.contractor.registration_number}`}
        className="source-link"
      >
        {contract.contractor.name}
      </Link>
    );
  if (contract.contractor_source)
    return <SourceEntity entity={contract.contractor_source} />;
  return <>Izpildītājs nav sasaistīts ar uzņēmumu reģistru</>;
}
