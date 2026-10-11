"use client";

import Link from "next/link";
import { number, plural } from "@/lib/format";
import { percent } from "@/lib/procurement";
import { eurShort } from "@/lib/procurement-extras";
import { useFetched } from "./company-tab-ui";
import styles from "./data-overview.module.css";

type Overview = {
  available: boolean;
  eu_funding: number;
  programs: {
    program: string;
    label: string;
    projects: number;
    finished: number;
    eu_funding: number;
    total_cost: number;
    payments: number;
    with_payments: number;
    funds: { fund: string; projects: number; eu_funding: number }[];
  }[];
  years: { year: number; projects: number; eu_funding: number }[];
  recipients: {
    registration_number: string;
    name: string;
    projects: number;
    eu_funding: number;
    share: number | null;
  }[];
  note: string;
};

/** EU funding at a glance: programmes, funds, agreement years and the largest recipients. */
export default function FundingOverview() {
  const { data } = useFetched<Overview>(
    "/api/v1/funding/overview",
    "Projektu pārskatu neizdevās ielādēt.",
  );
  if (!data?.available) return null;
  const peak = Math.max(...data.years.map((y) => y.eu_funding), 1);
  return (
    <section
      className={`${styles.page} ${styles.overview}`}
      aria-labelledby="funding-overview-title"
    >
      <h2 id="funding-overview-title" className="sr-only">
        ES finansējuma pārskats
      </h2>
      <dl className={styles.stats}>
        {data.programs.map((p) => (
          <div key={p.program}>
            <dt>{p.label}</dt>
            <dd>{eurShort(p.eu_funding)}</dd>
            <small>
              ES finansējums · {number(p.projects)}{" "}
              {plural(p.projects, "projekts", "projekti")}, pabeigti{" "}
              {number(p.finished)}
            </small>
            <small>Kopējās izmaksas {eurShort(p.total_cost)}</small>
            <small>
              Publicētie maksājumi {eurShort(p.payments)} ·{" "}
              {number(p.with_payments)} no {number(p.projects)}{" "}
              {plural(p.projects, "projekta", "projektiem")}
            </small>
            <ul className={styles.funds}>
              {p.funds.map((f) => (
                <li key={f.fund}>
                  <span>{f.fund}</span>
                  <span className={styles.bar} aria-hidden="true">
                    <i
                      style={{
                        width: `${Math.max(2, (f.eu_funding / Math.max(p.eu_funding, 1)) * 100)}%`,
                      }}
                    />
                  </span>
                  <span>{eurShort(f.eu_funding)}</span>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </dl>
      <ul className={styles.years} aria-label="ES finansējums pēc līguma gada">
        {data.years.map((y) => (
          <li key={y.year}>
            <span>{y.year}</span>
            <span className={styles.bar} aria-hidden="true">
              <i
                style={{
                  width: `${Math.max(2, (y.eu_funding / peak) * 100)}%`,
                }}
              />
            </span>
            <span className={styles.yearValue}>
              {eurShort(y.eu_funding)} · {number(y.projects)}{" "}
              {plural(y.projects, "projekts", "projekti")}
            </span>
          </li>
        ))}
      </ul>
      {data.recipients.length > 0 && (
        <section className={styles.parties}>
          <h2>Lielākie finansējuma saņēmēji</h2>
          <ol>
            {data.recipients.map((r) => (
              <li key={r.registration_number}>
                <span className={styles.name}>
                  <Link
                    href={`/company/${r.registration_number}?section=funding#details`}
                  >
                    {r.name}
                  </Link>
                </span>
                <span className={styles.figure}>
                  {eurShort(r.eu_funding)}
                  {r.share !== null && <small>{percent(r.share)}</small>}
                </span>
                <span className={styles.count}>
                  {number(r.projects)}{" "}
                  {plural(r.projects, "projekts", "projekti")} · ES finansējums
                </span>
              </li>
            ))}
          </ol>
        </section>
      )}
      <details className={styles.note}>
        <summary>Kā aprēķināts</summary>
        <p>{data.note}</p>
      </details>
    </section>
  );
}
