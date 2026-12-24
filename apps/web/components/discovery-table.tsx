"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowLeftRight, ArrowRight } from "lucide-react";
import { money, number } from "@shared/lib/format";
import type { WebPresence } from "@shared/lib/types";
import {
  type WagePoint,
  wageChange,
  wagePeriod,
  wageUnavailable,
  wageValue,
} from "@shared/lib/wages";
import styles from "./company-discovery-wages.module.css";
import { CompanyIcon } from "./company-web";

export type DiscoveredCompany = {
  web_presence?: WebPresence | null;
  registration_number: string;
  name: string;
  address: string | null;
  industry: string | null;
  status: string;
  turnover: number | null;
  employees: number | null;
  wage_estimate: WagePoint | null;
};

/** The found companies; one highlight slides to the hovered or focused row. */
export default function DiscoveryTable({
  companies,
  year,
  resetKey,
}: {
  companies: DiscoveredCompany[];
  /** Reporting year of the turnover and employee figures. */
  year: number;
  /** A new selection removes the row highlight. */
  resetKey: string;
}) {
  const rowSurface = useRef<HTMLDivElement>(null);
  const [rowHighlight, setRowHighlight] = useState<{
    top: number;
    height: number;
  } | null>(null);
  useEffect(() => setRowHighlight(null), [resetKey]);
  function highlightRow(row: HTMLTableRowElement) {
    const surface = rowSurface.current;
    if (!surface) return;
    const rect = row.getBoundingClientRect();
    setRowHighlight({
      top: rect.top - surface.getBoundingClientRect().top,
      height: rect.height,
    });
  }
  return (
    <div
      className="company-row-surface"
      ref={rowSurface}
      onPointerLeave={() => setRowHighlight(null)}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget))
          setRowHighlight(null);
      }}
    >
      {rowHighlight && (
        <span
          aria-hidden="true"
          className="company-row-highlight"
          style={{
            transform: `translateY(${rowHighlight.top}px)`,
            height: rowHighlight.height,
          }}
        />
      )}
      <table role="table" className={`discovery-table ${styles.table}`}>
        <caption className="sr-only">
          Uzņēmumi · {year}. gada individuālie pārskati EUR; algas aplēse pēc
          jaunākajiem VID datiem
        </caption>
        <thead role="rowgroup">
          <tr role="row">
            <th role="columnheader">Uzņēmums</th>
            <th role="columnheader">Apgrozījums · {year}</th>
            <th role="columnheader">Darbinieki</th>
            <th role="columnheader">
              Vid. bruto alga
              <span className={styles.headingNote}>VID · jaunākie dati</span>
            </th>
            <th role="columnheader">
              <span className="sr-only">Salīdzināt</span>
            </th>
          </tr>
        </thead>
        <tbody role="rowgroup">
          {companies.map((company) => (
            <tr
              role="row"
              key={company.registration_number}
              onPointerEnter={(event) => {
                if (event.pointerType !== "touch")
                  highlightRow(event.currentTarget);
              }}
              onFocus={(event) => highlightRow(event.currentTarget)}
            >
              <td role="cell">
                <div className={styles.companyIdentity}>
                  <CompanyIcon presence={company.web_presence} />
                  <div className={styles.companyText}>
                    <Link
                      className="discovery-name"
                      href={`/company/${company.registration_number}`}
                    >
                      {company.name}
                      <ArrowRight size={15} />
                    </Link>
                    <p>
                      {company.address || company.registration_number}
                      {company.industry ? ` · NACE ${company.industry}` : ""}
                      {company.status === "inactive" ? " · Neaktīvs" : ""}
                    </p>
                  </div>
                </div>
              </td>
              <td role="cell">
                <span className={styles.mobileMetricLabel}>
                  Apgrozījums · {year}
                </span>
                {money(company.turnover, "EUR")}
                <span className="discovery-mobile-employees">
                  {number(company.employees)} darbinieki
                </span>
              </td>
              <td role="cell">{number(company.employees)}</td>
              <td role="cell">
                <span className={styles.mobileMetricLabel}>
                  Bruto alga · VID aplēse
                </span>
                <WageSnapshot point={company.wage_estimate ?? null} />
              </td>
              <td role="cell">
                <span className="discovery-row-actions">
                  <Link
                    className="compare-discovery"
                    href={`/compare?left=${company.registration_number}`}
                    aria-label={`Salīdzināt ${company.name}`}
                    title="Salīdzināt"
                  >
                    <ArrowLeftRight size={17} />
                  </Link>
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function WageSnapshot({ point }: { point: WagePoint | null }) {
  const change = wageChange(point);
  const changeTitle = wageChangeTitle(point);
  return (
    <span
      className={styles.salary}
      title={
        wageUnavailable(point) ||
        `Aplēstā mēneša bruto alga pēc VID datiem. ${changeTitle}`
      }
    >
      <span className={styles.value}>
        <span>{wageValue(point)}</span>
        {change && (
          <span className={styles.change} aria-label={changeTitle}>
            {change}
          </span>
        )}
      </span>
      {point && (
        <span className={styles.period}>{wagePeriod(point.period)}</span>
      )}
    </span>
  );
}

/** "Pret 2025. 1. cet.: +35 EUR/mēn. (+2,1%)"; empty without an earlier period. */
function wageChangeTitle(point: WagePoint | null) {
  if (!point?.change_from) return "";
  const { change_amount_eur: amount, change_percent: percent } = point;
  const amountText =
    amount != null ? `${amount > 0 ? "+" : ""}${number(amount)} EUR/mēn.` : "";
  const percentText = percent != null ? ` (${wageChange(point)})` : "";
  return `Pret ${wagePeriod(point.change_from)}: ${amountText}${percentText}`;
}
