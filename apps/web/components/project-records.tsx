"use client";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { date, money, number } from "@shared/lib/format";
import type { FundingDetail } from "@shared/lib/funding";
import ScrollResults from "./scroll-results";
import SourceEntity from "@shared/components/source-entity";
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

/** The project's published payments and contract records, one tab each. */
export default function ProjectRecords({
  project,
  records,
}: {
  project: FundingDetail;
  records: ProjectRecordsState;
}) {
  const { tab, switchTab, payments, contracts, loading } = records;
  const kind = recordKinds[tab];
  const { items, total } = records[tab];
  return (
    <>
      <div
        className="comparison-view"
        role="group"
        aria-label="Projekta ieraksti"
      >
        <button
          aria-pressed={tab === "payments"}
          onClick={() => switchTab("payments")}
        >
          Maksājumi
          {project.payment_count ? ` · ${number(project.payment_count)}` : ""}
        </button>
        <button
          aria-pressed={tab === "contracts"}
          onClick={() => switchTab("contracts")}
        >
          Līgumu ieraksti
          {project.contracts.total
            ? ` · ${number(project.contracts.total)}`
            : ""}
        </button>
      </div>
      <div id="project-records" className="project-records" aria-busy={loading}>
        {!total ? (
          <p className="browse-empty">Šajā avota kopijā {kind.none} nav.</p>
        ) : (
          <>
            <p className="funding-context-note">{kind.note}</p>
            <ScrollResults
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
          </>
        )}
        {records.capped && (
          <p className="funding-context-note">
            Parādīti {number(items.length)} no {number(total)} ierakstiem.
            Pārējie ieraksti pieejami{" "}
            <a href={project.source_url} target="_blank" rel="noreferrer">
              datu avotā
            </a>
            .
          </p>
        )}
      </div>
    </>
  );
}

function PaymentsTable({
  payments,
}: {
  payments: FundingDetail["payments"]["items"];
}) {
  return (
    <table className="funding-payments">
      <thead>
        <tr>
          <th>Datums</th>
          <th>Summa, EUR</th>
        </tr>
      </thead>
      <tbody>
        {payments.map((payment, index) => (
          <tr key={index}>
            <td>{date(payment.date)}</td>
            <td>{money(payment.amount, "EUR")}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

type Contract = FundingDetail["contracts"]["items"][number];

function ContractList({ contracts }: { contracts: Contract[] }) {
  return (
    <ul className="project-contracts">
      {contracts.map((contract, index) => (
        <li key={index}>
          <div>
            <h2>{contract.reference || "Iepirkuma līgums"}</h2>
            <Contractor contract={contract} />
            <p>
              {contract.date
                ? `Lēmums publicēts ${date(contract.date)}`
                : "Lēmuma datums nav norādīts"}
              {contract.procedure ? ` · ${contract.procedure}` : ""}
            </p>
          </div>
          <div className="contract-amount">
            <strong>{money(contract.amount, "EUR")}</strong>
            {contract.amount_scope === "project_share" && (
              <small>Uz projektu attiecināmā summa</small>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}

function Contractor({ contract }: { contract: Contract }) {
  if (contract.contractor)
    return (
      <Link href={`/company/${contract.contractor.registration_number}`}>
        {contract.contractor.name}
        <ArrowUpRight size={14} />
      </Link>
    );
  if (contract.contractor_source)
    return (
      <p>
        <SourceEntity entity={contract.contractor_source} />
      </p>
    );
  return <span>Izpildītājs nav sasaistīts ar uzņēmumu reģistru</span>;
}
