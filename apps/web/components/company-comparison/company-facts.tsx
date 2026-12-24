import { ArrowUpRight } from "lucide-react";
import type { Profile } from "@shared/lib/types";
import { date } from "@shared/lib/format";
import { companyInsightName } from "@shared/lib/financial-insights";

const facts: [label: string, value: (profile: Profile) => string][] = [
  ["Reģistrēts", (p) => date(p.company.registered_on)],
  ["Juridiskā forma", (p) => p.company.legal_form || "—"],
  [
    "Darbības joma",
    (p) => p.company.industry_label || p.company.industry || "—",
  ],
  ["Juridiskā adrese", (p) => p.company.address || "—"],
  [
    "PVN statuss",
    (p) =>
      p.vat
        ? p.vat.active
          ? "PVN maksātājs"
          : "Izslēgts no PVN reģistra"
        : "Dati nav pieejami",
  ],
  [
    "VID reitings",
    (p) => (p.rating ? `${p.rating.value} · ${p.rating.description}` : "—"),
  ],
  ["Reitinga datums", (p) => date(p.rating?.date)],
];

/** Register facts of both companies, one row per fact. */
export function CompanyFacts({
  left,
  right,
}: {
  left: Profile;
  right: Profile;
}) {
  return (
    <details className="compare-section compare-company-details">
      <summary>Uzņēmumu dati</summary>
      <table className="compare-table compare-facts">
        <caption className="sr-only">
          Reģistrācija un publiskie uzņēmumu dati
        </caption>
        <colgroup>
          <col />
          <col />
          <col />
        </colgroup>
        <thead>
          <tr>
            <th scope="col">
              <span className="sr-only">Rādītājs</span>
            </th>
            {[left, right].map((p) => (
              <th scope="col" key={p.company.registration_number}>
                {companyInsightName(p.company)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {facts.map(([label, value]) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              <td>{value(left)}</td>
              <td>{value(right)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

export function ComparisonSources({
  left,
  right,
}: {
  left: Profile;
  right: Profile;
}) {
  return (
    <details className="compare-sources">
      <summary>Datu avoti un aktualitāte</summary>
      <div>
        {[left, right].map((p) => (
          <section key={p.company.registration_number}>
            <h3>{companyInsightName(p.company)}</h3>
            <p>Datu kopija: {date(p.coverage.snapshot_at)}</p>
            {p.sources.map((source, i) => (
              <p key={`${source.name}:${i}`}>
                <a href={source.url} target="_blank" rel="noreferrer">
                  {source.name}
                  <ArrowUpRight size={12} />
                </a>{" "}
                · {date(source.observed_at)}
              </p>
            ))}
          </section>
        ))}
      </div>
    </details>
  );
}
