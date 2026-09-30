"use client";
import { useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  ArrowUpRight,
  ArrowDownRight,
  ChevronDown,
  Download,
  Columns2,
} from "lucide-react";
import type { Financial, Profile } from "@/lib/types";
import { date, money, number, reportLabel } from "@/lib/format";

import FinancialCharts from "./financial-charts";
import FinancialInsights from "./financial-insights";
import { companyInsightName } from "@/lib/financial-insights";
import CompleteReports from "./complete-reports";
import Select from "./select";
import People from "./people";
import CopyableFact from "./copyable-fact";
import CopyButton from "./copy-button";
import CopyPixels from "./copy-pixels";
import RelationshipGraph from "./relationship-graph";
import {
  Taxes,
  SupplementalSection,
  DataSources,
} from "./supplemental-sections";
import { CompanyFunding } from "./funding-search";
import { quarterSection, sourceLabels } from "@/lib/supplemental";
import { fullYear, periodCaption } from "@/lib/financial";

function Disclosure({
  title,
  description,
  count,
  children,
  onOpen,
  className = "",
}: {
  title: string;
  description?: string;
  count?: number;
  children: React.ReactNode;
  onOpen?: () => void;
  className?: string;
}) {
  return (
    <details
      name="company-sections"
      className={`disclosure ${className}`}
      onToggle={(e) => {
        if (e.currentTarget.open) onOpen?.();
      }}
    >
      <summary>
        <div>
          <h2>
            {title}
            {count !== undefined && (
              <span className="section-count">{number(count)}</span>
            )}
          </h2>
          {description && <p>{description}</p>}
        </div>
        <ChevronDown size={20} />
      </summary>
      <div className="disclosure-content">{children}</div>
    </details>
  );
}
function Change({
  current,
  previous,
  currencyMatch,
  employee = false,
  year,
}: {
  current: number | null;
  previous: number | null;
  currencyMatch: boolean;
  employee?: boolean;
  year?: number;
}) {
  if (current == null || previous == null || !currencyMatch)
    return <span className="metric-change">Salīdzinājums nav pieejams</span>;
  const diff = current - previous;
  if (!employee && (previous <= 0 || current < 0))
    return (
      <span className="metric-change">
        Iepriekšējā gadā: {number(previous)}
      </span>
    );
  const value = employee ? diff : (diff / Math.abs(previous)) * 100;
  return (
    <span
      className={`metric-change ${diff < 0 ? "is-negative" : diff > 0 ? "is-positive" : ""}`}
    >
      {diff > 0 ? (
        <ArrowUpRight size={15} />
      ) : diff < 0 ? (
        <ArrowDownRight size={15} />
      ) : (
        <span>—</span>
      )}
      {value > 0 ? "+" : ""}
      {number(value, 1)}
      {employee ? "" : " %"} <span>pret {year}. gadu</span>
    </span>
  );
}
function AnnualTable({ reports }: { reports: Financial[] }) {
  const [all, setAll] = useState(false);
  const rows = all ? reports : reports.slice(0, 7);
  return (
    <>
      <div className="table-scroll">
        <table className="annual-table">
          <thead>
            <tr>
              <th scope="col">Gads</th>
              <th scope="col">Apgrozījums</th>
              <th scope="col">Pārskata gada peļņa</th>
              <th scope="col">Aktīvi</th>
              <th scope="col">Darbinieki</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row, i) => (
              <tr key={row.id} className={i === 0 ? "latest-row" : ""}>
                <th
                  scope="row"
                  title={`${date(row.period_start)} – ${date(row.period_end)}`}
                >
                  {row.year}
                  {i === 0 && (
                    <span className="sr-only"> — jaunākais pārskats</span>
                  )}
                  {periodCaption(row, reports) && (
                    <small className="period-caption">
                      {periodCaption(row, reports)}
                    </small>
                  )}
                </th>
                <td>{money(row.turnover, row.currency)}</td>
                <td
                  className={
                    row.profit != null && row.profit < 0 ? "negative" : ""
                  }
                >
                  {money(row.profit, row.currency)}
                </td>
                <td>{money(row.assets, row.currency)}</td>
                <td>{number(row.employees)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {reports.length > 7 && (
        <button className="table-more" onClick={() => setAll(!all)}>
          {all
            ? "Rādīt pēdējos 7 pārskatus"
            : `Visi ${reports.length} gada pārskati`}
          <ChevronDown size={15} className={all ? "rotate" : ""} />
        </button>
      )}
    </>
  );
}
export default function ProfileView({ data }: { data: Profile }) {
  const { company, financials, people, taxes, vat, rating, sources, coverage } =
    data;
  const types = Array.from(new Set(financials.map((r) => r.type)));
  const defaultType =
    types.find((t) => t === "UGP" || t === "individual") || types[0] || "";
  const [type, setType] = useState(defaultType);
  const [graphOpen, setGraphOpen] = useState(false);
  const [fundingOpen, setFundingOpen] = useState(false);
  const [copyRipple, setCopyRipple] = useState(0);
  const reports = useMemo(
    () =>
      financials
        .filter((r) => r.type === type)
        .sort((a, b) =>
          String(b.period_end || b.year).localeCompare(
            String(a.period_end || a.year),
          ),
        ),
    [financials, type],
  );
  const latest = reports[0];
  const previous =
    latest && fullYear(latest)
      ? reports.find(
          (r) =>
            fullYear(r) &&
            r.year === latest.year - 1 &&
            r.currency === latest.currency &&
            r.period_start?.slice(5) === latest.period_start?.slice(5) &&
            r.period_end?.slice(5) === latest.period_end?.slice(5),
        )
      : undefined;
  const shortName =
    company.raw?.type && company.raw?.name_in_quotes
      ? `${String(company.raw.type)} “${String(company.raw.name_in_quotes)}”`
      : company.name;
  const facts = [
    ...(shortName !== company.name ? [["Pilns nosaukums", company.name]] : []),
    ["Reģistrācijas numurs", company.registration_number],
    ...(vat ? [["PVN numurs", vat.number]] : []),
    ...(vat?.registered_on
      ? [["PVN reģistrēts", date(vat.registered_on)]]
      : []),
    ...(vat?.excluded_on ? [["PVN izslēgts", date(vat.excluded_on)]] : []),
    ["Juridiskā forma", company.legal_form],
    ["Reģistrēts", date(company.registered_on)],
    ["Juridiskā adrese", company.address],
    ["Reģistrs", company.register],
    ["SEPA identifikators", company.sepa],
    ...(company.terminated_on
      ? [["Darbība izbeigta", date(company.terminated_on)]]
      : []),
    ...(company.closed_on && /^\d{4}-\d{2}-\d{2}/.test(company.closed_on)
      ? [["Slēgts", date(company.closed_on)]]
      : []),
  ];
  return (
    <main id="main" className="profile">
      <nav className="profile-breadcrumb" aria-label="Atpakaļ">
        <Link href="/">
          <ArrowLeft size={15} />
          Uzņēmumu meklēšana
        </Link>
        <a
          className="official-link"
          href={`https://info.ur.gov.lv/#/legal-entity/${company.registration_number}`}
          target="_blank"
          rel="noreferrer"
        >
          UR informācija <ArrowUpRight size={14} />
        </a>
      </nav>
      <section className="company-heading">
        <div>
          <div className="company-meta">
            <span
              className={`status ${company.status === "active" ? "active" : "inactive"}`}
            >
              <i />
              {company.status === "active" ? "Aktīvs" : "Neaktīvs"}
            </span>
            {vat && (
              <span className={`status ${vat.active ? "active" : "inactive"}`}>
                <i />
                {vat.active ? "PVN maksātājs" : "Izslēgts no PVN reģistra"}
              </span>
            )}
            <span className="company-registration">
              <span>Reģ. Nr. {company.registration_number}</span>
              <CopyButton
                value={company.registration_number}
                label="Kopēt reģistrācijas numuru"
                compact
              />
            </span>
          </div>
          <h1>{shortName}</h1>
          {company.industry && (
            <p className="company-industry">
              {company.industry_label || `NACE ${company.industry}`}
              <span className="industry-code">
                {company.industry_label ? `NACE ${company.industry}` : ""}
              </span>
            </p>
          )}
        </div>
        <Link
          className="compare-action"
          href={`/compare?left=${company.registration_number}`}
        >
          <Columns2 size={16} />
          Salīdzināt
        </Link>
      </section>
      <section className="overview" aria-label="Rekvizīti un gada pārskati">
        <div className="overview-heading">
          <div>
            <h2>
              {latest ? `${latest.year}. gada pārskats` : "Gada pārskati"}
            </h2>
            {latest && periodCaption(latest, reports) && (
              <p>{periodCaption(latest, reports)}</p>
            )}
          </div>
          {types.length > 1 ? (
            <Select
              label="Pārskata veids"
              value={type}
              onValueChange={setType}
              options={types.map((t) => ({
                value: t,
                label: reportLabel(t),
              }))}
            />
          ) : null}
        </div>
        {latest && (
          <div className="metrics">
            {(
              [
                { key: "turnover", label: "Apgrozījums" },
                { key: "profit_after_tax", label: "Peļņa pēc nodokļiem" },
                { key: "assets", label: "Aktīvi" },
                { key: "employees", label: "Darbinieki" },
              ] as const
            ).map((m) => (
              <div className="metric" key={m.key}>
                <p>{m.label}</p>
                <strong
                  className={`${m.key === "profit_after_tax" && latest.profit_after_tax != null ? (latest.profit_after_tax < 0 ? "negative" : latest.profit_after_tax > 0 ? "positive" : "") : ""} ${number(latest[m.key]).length > 12 ? "long-number" : ""}`}
                >
                  {m.key === "employees"
                    ? number(latest[m.key])
                    : number(latest[m.key])}
                  {m.key !== "employees" && latest[m.key] != null && (
                    <small>{latest.currency}</small>
                  )}
                </strong>
                <Change
                  current={latest[m.key]}
                  previous={previous?.[m.key] ?? null}
                  currencyMatch={latest.currency === previous?.currency}
                  employee={m.key === "employees"}
                  year={previous?.year}
                />
              </div>
            ))}
          </div>
        )}
        <FinancialInsights
          left={{
            name: companyInsightName(company),
            registrationNumber: company.registration_number,
            reports,
            report: latest,
          }}
        />
        <div className="overview-grid">
          <section className="company-facts">
            {copyRipple > 0 && <CopyPixels key={copyRipple} />}
            <div className="subsection-heading">
              <h3>Rekvizīti</h3>
              <CopyButton
                value={`${company.name}\n${facts.map(([k, v]) => `${k}: ${v || "—"}`).join("\n")}`}
                label="Kopēt"
                onCopied={() => setCopyRipple((current) => current + 1)}
              />
            </div>
            <dl className="facts-list">
              {facts.map(([label, value]) => (
                <CopyableFact
                  key={label}
                  label={String(label)}
                  value={value == null ? null : String(value)}
                />
              ))}
            </dl>
          </section>
          <section className="annual-section">
            <div className="subsection-heading">
              <h3>Gada pārskati</h3>
              {reports.length > 0 && (
                <a
                  className="button small"
                  href={`/api/v1/companies/${company.registration_number}/financials.csv`}
                  download
                >
                  <Download size={14} />
                  CSV
                </a>
              )}
            </div>
            {reports.length ? (
              <AnnualTable reports={reports} />
            ) : (
              <p className="empty-inline">
                Šajā datu kopijā gada pārskati nav pieejami.
              </p>
            )}
          </section>
        </div>
      </section>
      <div className="secondary-sections">
        {reports.length > 0 && (
          <Disclosure title="Finanšu dinamika" className="financial-disclosure">
            <FinancialCharts reports={reports} />
          </Disclosure>
        )}
        {financials.length > 0 && (
          <Disclosure
            title="Finanšu pārskats"
            className="financial-disclosure complete-reports-disclosure"
          >
            <CompleteReports reports={financials} />
          </Disclosure>
        )}
        <Disclosure title="Cilvēki un īpašnieki">
          <People groups={people.groups} />
        </Disclosure>
        <Disclosure
          title="Uzņēmuma saistības"
          onOpen={() => setGraphOpen(true)}
        >
          {graphOpen && <RelationshipGraph id={company.registration_number} />}
        </Disclosure>
        {(taxes.length > 0 ||
          rating ||
          data.sections.some(
            (s) => s.id === quarterSection && s.rows.length > 0,
          )) && (
          <Disclosure title="Nodokļi un nodarbinātība">
            <Taxes
              taxes={taxes}
              rating={rating}
              quarterly={data.sections.find((s) => s.id === quarterSection)}
            />
          </Disclosure>
        )}
        {!!data.funding_count && (
          <Disclosure title="Finansējums" onOpen={() => setFundingOpen(true)}>
            {fundingOpen && (
              <CompanyFunding company={company.registration_number} />
            )}
          </Disclosure>
        )}
        {data.sections
          .filter(
            (s) =>
              s.id !== quarterSection &&
              !(s.id === "eu_projects" && data.funding_count != null),
          )
          .map((section) => (
            <Disclosure
              key={section.id}
              title={sourceLabels[section.id] || "Papildu reģistra dati"}
            >
              <SupplementalSection
                section={section}
                company={company.registration_number}
              />
            </Disclosure>
          ))}
        <Disclosure title="Datu avoti un aktualitāte">
          <DataSources sources={sources} snapshot={coverage.snapshot_at} />
        </Disclosure>
      </div>
    </main>
  );
}
