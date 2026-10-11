"use client";
import Link from "next/link";
import { date, money, number } from "@/lib/format";
import {
  type ScreeningCompany,
  recordDetails,
  officialDetails,
  stateAidDetails,
  sanctionDetails,
  listMatchLine,
} from "@/lib/screening";
import { listCounts } from "@/lib/sanctions";
import styles from "./company-screening.module.css";

export const unknown = "nav datu";

/** A missing value: a dash for the eye, the reason for tooltips and screen readers. */
export function Missing({ title = unknown }: { title?: string }) {
  return (
    <span className={styles.missing} title={title}>
      <span aria-hidden="true">—</span>
      <span className="sr-only">{title}</span>
    </span>
  );
}

export function Amount({ value }: { value: number | null | undefined }) {
  if (value == null) return <Missing />;
  return (
    <span data-negative={value < 0 || undefined}>
      {number(value, Number.isInteger(value) ? 0 : 2)}
    </span>
  );
}

export function Financials({
  company,
  year,
}: {
  company: ScreeningCompany;
  year: number | null;
}) {
  const report = company.financial;
  if (!report) {
    const title = `${unknown}: nav ${year ?? "izvēlētā"}. gada individuālā gada pārskata EUR`;
    return (
      <>
        <td className={styles.number}>
          <Missing title={title} />
          {company.latest_report_year != null && (
            <small className={styles.hint}>
              jaunākais: {company.latest_report_year}
            </small>
          )}
        </td>
        <td className={styles.number}>
          <Missing title={title} />
        </td>
        <td className={styles.number}>
          <Missing title={title} />
        </td>
        <td className={styles.number}>
          <Missing title={title} />
        </td>
      </>
    );
  }
  return (
    <>
      <td className={styles.number}>
        <Amount value={report.turnover} />
      </td>
      <td className={styles.number}>
        <Amount value={report.profit_after_tax} />
      </td>
      <td className={styles.number}>
        <Amount value={report.employees} />
      </td>
      <td className={styles.number}>
        <Amount value={report.equity} />
      </td>
    </>
  );
}

export function RegisterCell({ company }: { company: ScreeningCompany }) {
  if (!company.register_records.length)
    return <Missing title={`${unknown}: šajā UR datu kopijā ierakstu nav`} />;
  return (
    <ul className={styles.records}>
      {company.register_records.map((record) => (
        <li
          key={`${record.kind}:${record.label}`}
          data-open={record.open || undefined}
        >
          <span>{record.label}</span>
          <small>{recordDetails(record)}</small>
        </li>
      ))}
    </ul>
  );
}

export function OfficialCell({
  company,
  checked,
}: {
  company: ScreeningCompany;
  checked: boolean;
}) {
  const records = company.official_records || [];
  if (!records.length)
    return (
      <Missing
        title={
          checked
            ? `${unknown}: pēdējā VID minimālās algas sarakstā un PTAC sarakstos ierakstu nav`
            : `${unknown}: VID un PTAC saraksti nav importēti`
        }
      />
    );
  return (
    <ul className={styles.records}>
      {records.map((record) => (
        <li key={record.family} data-open>
          <span>{record.label}</span>
          <small>{officialDetails(record)}</small>
        </li>
      ))}
    </ul>
  );
}

export function StateAidCell({
  company,
  sourceDate,
}: {
  company: ScreeningCompany;
  sourceDate: string | null;
}) {
  const aid = company.state_aid;
  if (!aid)
    return (
      <Missing
        title={`${unknown}: Finanšu ministrijas de minimis reģistrā (${date(sourceDate)}) ierakstu nav`}
      />
    );
  return (
    <ul className={styles.records}>
      <li data-open>
        <span>{money(Math.round(aid.amount_eur))}</span>
        <small>{stateAidDetails(aid)}</small>
      </li>
    </ul>
  );
}

export function SanctionsCell({
  company,
  sourceDate,
}: {
  company: ScreeningCompany;
  sourceDate: string | null;
}) {
  const copy = sourceDate
    ? `UR sankciju datu kopijā (faila datums ${date(sourceDate)})`
    : "UR sankciju datu kopijā";
  if (!company.sanctions.length)
    return (
      <span
        className={styles.noData}
        title={`${copy} ierakstu nav. Tas nav apliecinājums, ka uzņēmums nav sankciju sarakstos.`}
      >
        {unknown}
      </span>
    );
  const details = company.sanctions.map(sanctionDetails);
  return (
    <span className={styles.sanctions}>
      <strong>
        {company.sanctions.length}{" "}
        {company.sanctions.length === 1 ? "ieraksts" : "ieraksti"}
      </strong>
      {details.map((detail, index) => (
        <small key={index}>{detail}</small>
      ))}
    </span>
  );
}

export function ListsCell({
  company,
  checked,
}: {
  company: ScreeningCompany;
  checked: string;
}) {
  const lists = company.sanctions_lists;
  if (!lists) return <Missing />;
  if (!lists.matches.length)
    return (
      <span
        className={styles.noData}
        title={`Pārbaudīts pret: ${checked}. Tas neapliecina, ka sankciju risku nav.`}
      >
        {listCounts(lists.counts)}
      </span>
    );
  return (
    <span className={styles.sanctions}>
      <Link href={`/company/${company.registration_number}?section=sanctions`}>
        <strong>{listCounts(lists.counts)}</strong>
      </Link>
      {[...new Set(lists.matches.map(listMatchLine))].map((line) => (
        <small key={line}>{line}</small>
      ))}
    </span>
  );
}
