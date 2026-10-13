"use client";

import Link from "next/link";
import { number, plural } from "@/lib/format";
import { percent } from "@/lib/procurement";
import { eurShort } from "@/lib/procurement-extras";
import charts from "./charts.module.css";
import { sectionStyles as s } from "./section-ui";

export type FundingOverviewData = {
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
  years: {
    year: number;
    projects: number;
    eu_funding: number;
    programs?: Record<string, number>;
  }[];
  recipients: {
    registration_number: string;
    name: string;
    projects: number;
    eu_funding: number;
    share: number | null;
  }[];
  note: string;
};

// One green per programme, darkest for the oldest; the lightest takes dark text.
const programColours: Record<string, { k: string; fg: string }> = {
  "1420": { k: "#246b57", fg: "#fff" },
  "2127": { k: "#4f9a83", fg: "#fff" },
  af: { k: "#a9cfc1", fg: "#1d1d1f" },
};
const fundColours = ["#302f29", "#7a766c", "#b3ada0", "#d8d3c8"];
const colour = (program: string) =>
  programColours[program] || { k: "#c9c4b9", fg: "#1d1d1f" };

/** EU funding at a glance: programme split, agreement years and the largest recipients. */
export default function FundingOverview({
  data,
}: {
  data: FundingOverviewData;
}) {
  const projects = data.programs.reduce((a, p) => a + p.projects, 0);
  const finished = data.programs.reduce((a, p) => a + p.finished, 0);
  const years = data.years;
  const peak = Math.max(...years.map((y) => y.eu_funding), 1);
  const topRecipient = Math.max(...data.recipients.map((r) => r.eu_funding), 1);
  return (
    <section aria-labelledby="funding-overview-title">
      <h2 id="funding-overview-title" className={s.summary}>
        {eurShort(data.eu_funding)} ES finansējuma {number(projects)}{" "}
        {plural(projects, "projektā", "projektos")}.{" "}
        <span>
          {number(finished)} {plural(finished, "ir pabeigts", "ir pabeigti")}.
        </span>
      </h2>
      <div className={charts.split} aria-label="ES finansējums pa programmām">
        {data.programs.map((p) => {
          const c = colour(p.program);
          return (
            <div key={p.program} style={{ flex: `${p.eu_funding} 1 0` }}>
              <div
                className={charts.splitBar}
                style={{ ["--k" as string]: c.k, ["--fg" as string]: c.fg }}
              >
                <b>{eurShort(p.eu_funding)}</b>
                <span>{p.label}</span>
              </div>
              <dl className={charts.splitFacts}>
                <div>
                  <dd>
                    {number(p.projects)}{" "}
                    {plural(p.projects, "projekts", "projekti")}
                  </dd>
                  <dt> · pabeigti </dt>
                  <dd>{number(p.finished)}</dd>
                </div>
                <div>
                  <dt>Kopējās izmaksas </dt>
                  <dd>{eurShort(p.total_cost)}</dd>
                </div>
                <div>
                  <dt>Publicētie maksājumi </dt>
                  <dd>{eurShort(p.payments)}</dd>
                  <dt>
                    {" "}
                    · {number(p.with_payments)} no {number(p.projects)}
                  </dt>
                </div>
              </dl>
              {p.funds.length > 1 && (
                <>
                  <div className={charts.fundMix} aria-hidden="true">
                    {p.funds.map((f, i) => (
                      <i
                        key={f.fund}
                        style={{
                          width: `${(f.eu_funding / Math.max(p.eu_funding, 1)) * 100}%`,
                          background: fundColours[i] || fundColours[3],
                        }}
                      />
                    ))}
                  </div>
                  <ul className={charts.legend}>
                    {p.funds.map((f, i) => (
                      <li
                        key={f.fund}
                        style={{
                          ["--k" as string]: fundColours[i] || fundColours[3],
                        }}
                      >
                        {f.fund} {eurShort(f.eu_funding)}
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </div>
          );
        })}
      </div>
      <div className={charts.pair}>
        <figure className={`${charts.block} ${charts.yearChart}`}>
          <h2>Pēc līguma gada</h2>
          <p>
            ES finansējums projektiem, kuru līgums parakstīts attiecīgajā gadā
          </p>
          <ul className={charts.legend}>
            {data.programs.map((p) => (
              <li
                key={p.program}
                style={{ ["--k" as string]: colour(p.program).k }}
              >
                {p.label}
              </li>
            ))}
          </ul>
          <div className={charts.yearBars}>
            {years.map((y) => {
              const parts = data.programs
                .map((p) => [p.program, y.programs?.[p.program] || 0] as const)
                .filter(([, v]) => v > 0);
              return (
                <div
                  key={y.year}
                  className={charts.yearBar}
                  tabIndex={0}
                  aria-label={`${y.year}: ${eurShort(y.eu_funding)}, ${number(y.projects)} ${plural(y.projects, "projekts", "projekti")}`}
                  style={{
                    ["--h" as string]: `${(y.eu_funding / peak) * 100}%`,
                  }}
                >
                  {(parts.length ? parts : [["", y.eu_funding] as const]).map(
                    ([program, value]) => (
                      <i
                        key={program || "all"}
                        style={{
                          height: `${(value / peak) * 100}%`,
                          background: colour(program).k,
                        }}
                      />
                    ),
                  )}
                  <b>
                    {y.year}: {eurShort(y.eu_funding)} · {number(y.projects)}{" "}
                    {plural(y.projects, "projekts", "projekti")}
                  </b>
                </div>
              );
            })}
          </div>
          <div className={charts.yearAxis} aria-hidden="true">
            {years.map((y) => (
              <span key={y.year}>
                {y.year === years[0].year || y.year % 5 === 0
                  ? y.year
                  : `’${String(y.year).slice(2)}`}
              </span>
            ))}
          </div>
        </figure>
        {data.recipients.length > 0 && (
          <section className={charts.block}>
            <h2>Lielākie saņēmēji</h2>
            <p>ES finansējums kopā un daļa no visa · uzņēmumi UR kopijā</p>
            <ol className={charts.rank}>
              {data.recipients.slice(0, 10).map((r) => (
                <li key={r.registration_number}>
                  <span className={charts.name}>
                    <Link
                      href={`/company/${r.registration_number}?section=funding#details`}
                    >
                      {r.name}
                    </Link>
                    <small>
                      {number(r.projects)}{" "}
                      {plural(r.projects, "projekts", "projekti")}
                    </small>
                  </span>
                  <span className={charts.figure}>
                    {eurShort(r.eu_funding)}
                    {r.share !== null && <small>{percent(r.share)}</small>}
                  </span>
                  <span className={charts.share} aria-hidden="true">
                    <i
                      style={{
                        width: `${(r.eu_funding / topRecipient) * 100}%`,
                      }}
                    />
                  </span>
                </li>
              ))}
            </ol>
          </section>
        )}
      </div>
      <details className={s.sources}>
        <summary>Kā aprēķināts</summary>
        <p>{data.note}</p>
      </details>
    </section>
  );
}
