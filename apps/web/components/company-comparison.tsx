"use client";
import { useEffect, useId, useState, useTransition } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  ArrowUpRight,
  ArrowRight,
  Search,
  LoaderCircle,
  ArrowLeftRight,
} from "lucide-react";
import type { Company, Financial, Profile } from "@/lib/types";
import { date, money, number, reportLabel } from "@/lib/format";
import {
  comparisonKinds,
  reportKind,
  comparisonYears,
  comparisonUrl,
} from "@/lib/comparison";
import Select from "./select";
import ComparisonCharts from "./comparison-charts";
import FinancialInsights from "./financial-insights";
import {
  companyInsightName,
  latestComparable,
  selectReport,
} from "@/lib/financial-insights";

function CompanyPicker({
  exclude,
  onChoose,
  autoFocus = false,
  label,
}: {
  exclude?: string;
  onChoose: (id: string) => void;
  autoFocus?: boolean;
  label: string;
}) {
  const inputId = useId();
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<Company[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [finished, setFinished] = useState(false);
  useEffect(() => {
    setItems([]);
    setError("");
    setFinished(false);
    const q = query.trim();
    if (q.length < 2) {
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    const timer = setTimeout(async () => {
      try {
        const response = await fetch(
          `/api/v1/companies?q=${encodeURIComponent(q)}&limit=10`,
          { signal: controller.signal },
        );
        if (!response.ok) throw new Error();
        const data = await response.json();
        if (!controller.signal.aborted) {
          setItems(
            data.items.filter(
              (c: Company) => c.registration_number !== exclude,
            ),
          );
          setFinished(true);
        }
      } catch {
        if (!controller.signal.aborted) setError("Meklēšana neizdevās.");
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }, 200);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, exclude, attempt]);
  return (
    <div className="compare-picker">
      <label className="compare-picker-label" htmlFor={inputId}>
        {label}
      </label>
      <div className="compare-search">
        <Search size={17} />
        <input
          id={inputId}
          autoFocus={autoFocus}
          autoComplete="off"
          spellCheck={false}
          placeholder="Nosaukums vai reģistrācijas numurs"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        {loading && <LoaderCircle size={16} className="spin" />}
      </div>
      <div className="compare-search-status" role="status">
        {loading ? (
          "Meklē uzņēmumus…"
        ) : error ? (
          <>
            {error}{" "}
            <button
              className="text-button"
              onClick={() => setAttempt(attempt + 1)}
            >
              Mēģināt vēlreiz
            </button>
          </>
        ) : finished && !items.length ? (
          "Nav atrasts cits uzņēmums. Precizē nosaukumu vai reģistrācijas numuru."
        ) : query.length === 1 ? (
          "Ievadi vismaz 2 rakstzīmes."
        ) : (
          ""
        )}
      </div>
      {!!items.length && (
        <ul className="compare-results">
          {items.map((company) => (
            <li key={company.registration_number}>
              <button
                type="button"
                onClick={() => onChoose(company.registration_number)}
              >
                <span>
                  <strong>{company.name}</strong>
                  <small>
                    {company.registration_number} ·{" "}
                    {company.status === "active" ? "Aktīvs" : "Neaktīvs"}
                  </small>
                </span>
                <ArrowRight size={16} />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
function Slot({
  profile,
  exclude,
  onChoose,
  index,
  error,
  pending,
}: {
  profile: Profile | null;
  exclude?: string;
  onChoose: (id: string) => void;
  index: number;
  error: string;
  pending: boolean;
}) {
  const [editing, setEditing] = useState(!profile);
  const router = useRouter();
  return (
    <section
      className={`compare-slot company-color-${index}`}
      aria-label={`${index}. uzņēmums`}
      aria-busy={pending}
    >
      {profile && editing && (
        <div className="compare-slot-top">
          <button
            type="button"
            className="text-button"
            onClick={() => setEditing(false)}
          >
            Atcelt
          </button>
        </div>
      )}
      {error && (
        <p className="compare-note" role="alert">
          {error}{" "}
          <button className="text-button" onClick={() => router.refresh()}>
            Atkārtot
          </button>
        </p>
      )}
      {editing ? (
        <CompanyPicker
          exclude={exclude}
          onChoose={(id) => {
            if (profile) setEditing(false);
            onChoose(id);
          }}
          label={index === 1 ? "Pirmais uzņēmums" : "Otrais uzņēmums"}
          autoFocus={!!profile}
        />
      ) : (
        profile && (
          <>
            <Link
              className="compare-company-name"
              title={profile.company.name}
              href={`/company/${profile.company.registration_number}`}
            >
              {companyInsightName(profile.company)}
              <ArrowUpRight size={16} />
            </Link>
            <div className="compare-company-meta">
              <span>{profile.company.registration_number}</span>
              <span
                className={`status ${profile.company.status === "active" ? "active" : "inactive"}`}
              >
                <i />
                {profile.company.status === "active" ? "Aktīvs" : "Neaktīvs"}
              </span>
              <button
                type="button"
                className="text-button compare-change"
                onClick={() => setEditing(true)}
              >
                Mainīt
              </button>
            </div>
          </>
        )
      )}
    </section>
  );
}
const metrics: { key: keyof Financial; label: string; unit?: "people" }[] = [
  { key: "turnover", label: "Apgrozījums" },
  { key: "profit_after_tax", label: "Peļņa pēc nodokļiem" },
  { key: "extraordinary_dividends", label: "Ārkārtas dividendes" },
  { key: "profit", label: "Pārskata gada peļņa / zaudējumi" },
  { key: "assets", label: "Aktīvi" },
  { key: "equity", label: "Pašu kapitāls" },
  { key: "liabilities", label: "Saistības" },
  { key: "current_assets", label: "Apgrozāmie līdzekļi" },
  { key: "current_liabilities", label: "Īstermiņa saistības" },
  { key: "cash", label: "Nauda" },
  { key: "employees", label: "Darbinieki", unit: "people" },
];
function FinancialComparison({
  left,
  right,
  kind,
  onKindChange,
  kinds,
}: {
  left: Profile;
  right: Profile;
  kind: string;
  kinds: string[];
  onKindChange: (k: string) => void;
}) {
  const currencies = [
    ...new Set(
      [...left.financials, ...right.financials]
        .filter((r) => reportKind(r.type) === kind)
        .map((r) => r.currency)
        .filter((c) => c !== "UNKNOWN"),
    ),
  ];
  const [selectedCurrency, setCurrency] = useState(
    currencies.includes("EUR") ? "EUR" : currencies[0] || "UNKNOWN",
  );
  const currency = currencies.includes(selectedCurrency)
    ? selectedCurrency
    : currencies[0] || "UNKNOWN";
  const filteredLeft = left.financials.filter((r) => r.currency === currency),
    filteredRight = right.financials.filter((r) => r.currency === currency);
  const years = comparisonYears(filteredLeft, filteredRight, kind);
  const [selectedYear, setYear] = useState<number | undefined>(undefined);
  const preferred =
    latestComparable(filteredLeft, filteredRight, kind, currency)?.[0].year ??
    years.preferred;
  const year =
    selectedYear !== undefined && years.all.includes(selectedYear)
      ? selectedYear
      : preferred;
  const [view, setView] = useState<"charts" | "table">("charts");
  const reports = [
    year === undefined ? undefined : selectReport(filteredLeft, kind, year),
    year === undefined ? undefined : selectReport(filteredRight, kind, year),
  ];
  const both = reports[0] && reports[1];
  const samePeriods =
    both &&
    reports[0]!.period_start &&
    reports[0]!.period_end &&
    reports[0]!.period_start === reports[1]!.period_start &&
    reports[0]!.period_end === reports[1]!.period_end;
  return (
    <section className="compare-section" aria-label="Finanšu salīdzinājums">
      <div className="compare-context">
        <span className="compare-context-label">Pārskata gads</span>
        <div className="compare-filters">
          {years.all.length > 0 && (
            <Select
              label="Salīdzinājuma gads"
              value={String(year)}
              options={years.all.map((y) => ({
                value: String(y),
                label: String(y),
              }))}
              onValueChange={(y) => setYear(Number(y))}
            />
          )}
          {kinds.length > 1 && (
            <Select
              label="Pārskata veids"
              value={kind}
              options={kinds.map((k) => ({ value: k, label: reportLabel(k) }))}
              onValueChange={onKindChange}
            />
          )}
          {currencies.length > 1 ? (
            <Select
              label="Salīdzinājuma valūta"
              value={currency}
              options={currencies.map((c) => ({ value: c, label: c }))}
              onValueChange={(c) => {
                setCurrency(c);
                setYear(undefined);
              }}
            />
          ) : (
            <span className="compare-report-kind">
              {currency !== "UNKNOWN" ? currency : ""}
            </span>
          )}
        </div>
      </div>
      <FinancialInsights
        left={{
          name: companyInsightName(left.company),
          registrationNumber: left.company.registration_number,
          reports: left.financials,
          report: reports[0],
        }}
        right={{
          name: companyInsightName(right.company),
          registrationNumber: right.company.registration_number,
          reports: right.financials,
          report: reports[1],
        }}
      />
      {both && !samePeriods && (
        <p className="compare-note">
          Pārskatu periodi atšķiras vai nav norādīti; kopējs secinājums nav
          pieejams.
        </p>
      )}
      {!both && (
        <p className="compare-note">
          Izvēlētajā periodā nav abu uzņēmumu pārskatu {currency} valūtā.
        </p>
      )}
      <div className="comparison-view" role="group" aria-label="Finanšu skats">
        <button
          type="button"
          aria-pressed={view === "charts"}
          onClick={() => setView("charts")}
        >
          Grafiki
        </button>
        <button
          type="button"
          aria-pressed={view === "table"}
          onClick={() => setView("table")}
        >
          Tabula
        </button>
      </div>
      {view === "charts" ? (
        <ComparisonCharts
          left={left}
          right={right}
          kind={kind}
          currency={currency}
          selectedYear={year}
        />
      ) : (
        <>
          <table className="compare-table">
            <caption className="sr-only">
              {reportLabel(kind)} pārskati, {year}. gads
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
              <tr className="compare-period">
                <th scope="row">Pārskata periods</th>
                {reports.map((r, i) => (
                  <td key={i}>
                    {r ? (
                      <>
                        {date(r.period_start)}–{date(r.period_end)}
                      </>
                    ) : (
                      <span>{year}. gada pārskats nav pieejams</span>
                    )}
                  </td>
                ))}
              </tr>
              {metrics.map((metric) => (
                <tr key={metric.key}>
                  <th scope="row">{metric.label}</th>
                  {reports.map((report, i) => {
                    const value = report?.[metric.key];
                    const numeric = typeof value === "number" ? value : null;
                    return (
                      <td
                        key={i}
                        className={
                          (metric.key === "profit" ||
                            metric.key === "profit_after_tax") &&
                          numeric !== null &&
                          numeric < 0
                            ? "negative"
                            : ""
                        }
                      >
                        {metric.unit === "people"
                          ? number(numeric)
                          : money(numeric, report?.currency)}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
          {reports.some((report) =>
            metrics.some((metric) => report?.[metric.key] == null),
          ) && <p className="compare-footnote">— Dati nav pieejami.</p>}
        </>
      )}
    </section>
  );
}
export default function CompanyComparison({
  left,
  right,
  errors,
}: {
  left: Profile | null;
  right: Profile | null;
  errors: [string, string];
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const { kinds, preferred } = comparisonKinds(
    left?.financials || [],
    right?.financials || [],
  );
  const [selectedKind, setKind] = useState(preferred);
  const kind = kinds.includes(selectedKind) ? selectedKind : preferred;
  const ids = [
    left?.company.registration_number,
    right?.company.registration_number,
  ];
  const choose = (index: number, id: string) =>
    startTransition(() =>
      router.push(
        comparisonUrl(index === 0 ? id : ids[0], index === 1 ? id : ids[1]),
        { scroll: false },
      ),
    );
  const rows: [string, (p: Profile) => string][] = [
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
  return (
    <main id="main" className="profile compare-page">
      <nav className="profile-breadcrumb" aria-label="Atpakaļ">
        <Link href={ids[0] ? `/company/${ids[0]}` : "/"}>
          <ArrowLeft size={15} />
          {left ? "Atpakaļ uz uzņēmumu" : "Uzņēmumu meklēšana"}
        </Link>
      </nav>
      <div className="compare-title">
        <h1>Salīdzinājums</h1>
        {left && right && (
          <button
            type="button"
            className="compare-action compare-swap"
            aria-label="Samainīt uzņēmumus vietām"
            title="Samainīt uzņēmumus vietām"
            disabled={pending}
            onClick={() =>
              startTransition(() =>
                router.push(comparisonUrl(ids[1], ids[0]), { scroll: false }),
              )
            }
          >
            <ArrowLeftRight size={15} />
          </button>
        )}
      </div>
      <div className="compare-slots">
        <Slot
          profile={left}
          exclude={ids[1]}
          onChoose={(id) => choose(0, id)}
          index={1}
          error={errors[0]}
          pending={pending}
        />
        <Slot
          profile={right}
          exclude={ids[0]}
          onChoose={(id) => choose(1, id)}
          index={2}
          error={errors[1]}
          pending={pending}
        />
      </div>
      {pending && (
        <p className="loading-inline" role="status">
          <LoaderCircle className="spin" size={15} />
          Ielādē salīdzinājumu…
        </p>
      )}
      {left && right && (
        <div
          aria-busy={pending}
          className={pending ? "comparison-pending" : ""}
        >
          {kinds.length ? (
            <FinancialComparison
              key={`${kind}-${ids.join("-")}`}
              left={left}
              right={right}
              kind={kind}
              kinds={kinds}
              onKindChange={setKind}
            />
          ) : (
            <p className="empty-inline">
              Šiem uzņēmumiem finanšu pārskati nav pieejami.
            </p>
          )}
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
                {rows.map(([label, value]) => (
                  <tr key={label}>
                    <th scope="row">{label}</th>
                    <td>{value(left)}</td>
                    <td>{value(right)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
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
        </div>
      )}
    </main>
  );
}
