"use client";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { X, ArrowUpRight, ArrowDown, Download } from "lucide-react";
import {
  AreaChart,
  Area,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
} from "recharts";
import type { Company, Financial, Profile } from "@/lib/types";
import { date, money, number, reportLabel } from "@/lib/format";
import { fullYear, periodCaption } from "@/lib/financial";
import { companyInsightName } from "@/lib/financial-insights";
import Select from "@/components/select";
import CompleteReports from "@/components/complete-reports";
import FinancialInsights from "@/components/financial-insights";
import People from "@/components/people";
import RelationshipGraph from "@/components/relationship-graph";
import CompetitorComparison from "@/components/competitor-comparison";
import RegistryView from "@/components/registry-view";
import CompanyAddress from "@/components/company-address";
import IncomeSankey from "@/components/income-sankey";
import CompanyWages, { CompanyWageMetric } from "@/components/company-wages";
import { wageForYear } from "@/lib/wages";
import CopyButton from "@/components/copy-button";
import CopyableFact from "@/components/copyable-fact";
import ScrollResults from "@/components/scroll-results";
import CompanyBeforeAfter from "@/components/company-before-after";
import {
  Taxes,
  SupplementalSection,
  DataSources,
} from "@/components/supplemental-sections";
import { CompanyFunding } from "@/components/funding-search";
import { quarterSection } from "@/lib/supplemental";
import entryStyles from "./feature-entry-points.module.css";

const metrics = [
  ["turnover", "Apgrozījums"],
  ["profit_after_tax", "Peļņa pēc nodokļiem"],
  ["assets", "Aktīvi"],
  ["employees", "Darbinieki"],
] as const;
type Metric = (typeof metrics)[number][0];
const compact = (n: number) =>
  Math.abs(n) >= 1e6
    ? `${number(n / 1e6, 1)} milj.`
    : Math.abs(n) >= 1000
      ? `${number(n / 1000)} tūkst.`
      : number(n);
const sortReports = (rows: Financial[]) =>
  [...rows].sort((a, b) =>
    String(b.period_end || b.year).localeCompare(
      String(a.period_end || a.year),
    ),
  );

function Trend({
  reports,
  metric,
  selected,
}: {
  reports: Financial[];
  metric: Metric;
  selected: Financial;
}) {
  const points = [...reports].reverse().map((r) => ({
    ...r,
    label: periodCaption(r, reports)
      ? `${r.year} · ${date(r.period_end)}`
      : String(r.year),
  }));
  return (
    <div className="centrs-chart">
      <div className="centrs-chart-caption">
        <span>{metrics.find((m) => m[0] === metric)?.[1]}</span>
        <span>
          {metric === "employees" ? "Darbinieki" : selected.currency} ·{" "}
          {points[0]?.year}–{points.at(-1)?.year}
        </span>
      </div>
      {points.some((r) => r[metric] != null) ? (
        <div
          className="centrs-plot"
          role="img"
          aria-label={`${metrics.find((m) => m[0] === metric)?.[1]} pa gadiem`}
        >
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart
              data={points}
              margin={{ top: 12, right: 16, bottom: 0, left: 0 }}
            >
              <CartesianGrid vertical={false} stroke="#e9eeeb" />
              <XAxis
                dataKey="label"
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 11, fill: "#78817c" }}
                minTickGap={32}
              />
              <YAxis
                width={66}
                tickLine={false}
                axisLine={false}
                tickFormatter={compact}
                tick={{ fontSize: 11, fill: "#78817c" }}
                domain={[(v) => Math.min(0, v), "auto"]}
              />
              <ReferenceLine y={0} stroke="#d7dfda" />
              <Tooltip
                isAnimationActive={false}
                content={({ active, payload }) => {
                  const p = payload?.[0]?.payload as Financial | undefined;
                  return active && p ? (
                    <div className="financial-tooltip">
                      <span>
                        {date(p.period_start)}–{date(p.period_end)}
                      </span>
                      <strong>
                        {metric === "employees"
                          ? number(p[metric])
                          : money(p[metric], p.currency)}
                      </strong>
                    </div>
                  ) : null;
                }}
              />
              <Area
                dataKey={metric}
                type="linear"
                stroke="#1d6653"
                strokeWidth={2}
                fill="#1d6653"
                fillOpacity={0.035}
                connectNulls={false}
                isAnimationActive={false}
                dot={({ cx, cy, payload }) => (
                  <circle
                    key={payload.id}
                    cx={cx}
                    cy={cy}
                    r={payload.id === selected.id ? 4 : 2.4}
                    fill={
                      metric === "profit_after_tax" && payload[metric] < 0
                        ? "#b65750"
                        : "#1d6653"
                    }
                    stroke="white"
                    strokeWidth={1}
                  />
                )}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <p className="empty-inline">Šim rādītājam nav publicētu datu.</p>
      )}
    </div>
  );
}
function Change({
  report,
  previous,
  metric,
}: {
  report: Financial;
  previous?: Financial;
  metric: Metric;
}) {
  const a = report[metric],
    b = previous?.[metric];
  if (a == null || b == null || (metric !== "employees" && (b <= 0 || a < 0)))
    return null;
  const delta = metric === "employees" ? a - b : ((a - b) / b) * 100;
  return (
    <span className="centrs-change">
      <span
        className={
          metric === "profit_after_tax"
            ? delta < 0
              ? "negative"
              : "positive"
            : ""
        }
      >
        {delta > 0 ? "+" : ""}
        {number(delta, 1)}
        {metric === "employees" ? "" : "%"}
      </span>
      <span> pret {previous?.year}.</span>
    </span>
  );
}
function ReportTable({
  reports,
  company,
}: {
  reports: Financial[];
  company: string;
}) {
  const [shown, setShown] = useState(10);
  useEffect(() => setShown(10), [company, reports]);
  return (
    <>
      <div className="section-title">
        <h2>Gada pārskati</h2>
        <a
          className="button small"
          href={`/api/v1/companies/${company}/financials.csv`}
          download
        >
          <Download size={14} />
          CSV
        </a>
      </div>
      <ScrollResults
        label="Gada pārskatu tabula"
        hasMore={shown < reports.length}
        onLoadMore={() =>
          setShown((count) => Math.min(count + 10, reports.length))
        }
        resetKey={company}
      >
        <table className="annual-table">
          <thead>
            <tr>
              <th>Gads</th>
              <th>Apgrozījums</th>
              <th>Peļņa pēc nodokļiem</th>
              <th>Pārskata gada peļņa</th>
              <th>Aktīvi</th>
              <th>Darbinieki</th>
            </tr>
          </thead>
          <tbody>
            {reports.slice(0, shown).map((r) => (
              <tr key={r.id}>
                <th scope="row">
                  {r.year}
                  {periodCaption(r, reports) && (
                    <small>{periodCaption(r, reports)}</small>
                  )}
                </th>
                <td>{money(r.turnover, r.currency)}</td>
                <td>{money(r.profit_after_tax, r.currency)}</td>
                <td>{money(r.profit, r.currency)}</td>
                <td>{money(r.assets, r.currency)}</td>
                <td>{number(r.employees)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollResults>
    </>
  );
}

export default function Centrs({
  data,
  initialSection = "people",
}: {
  data: Profile;
  initialSection?: string;
}) {
  const { company: c, financials, people, taxes, vat, rating } = data,
    id = c.registration_number;
  const wages = data.wages || { latest: null, history: [] };
  const types = [...new Set(financials.map((r) => r.type))];
  const [type, setType] = useState(
    types.find((t) => t === "UGP" || t === "individual") || types[0] || "",
  );
  const reports = useMemo(
    () => sortReports(financials.filter((r) => r.type === type)),
    [financials, type],
  );
  const currencies = [...new Set(reports.map((r) => r.currency))];
  const [chosenCurrency, setCurrency] = useState(reports[0]?.currency || "EUR");
  const currency = currencies.includes(chosenCurrency)
    ? chosenCurrency
    : currencies[0];
  const series = reports.filter((r) => r.currency === currency);
  const [yearId, setYearId] = useState(series[0]?.id || "");
  const selected = series.find((r) => r.id === yearId) || series[0];
  const previous =
    selected && fullYear(selected)
      ? series.find(
          (r) =>
            fullYear(r) &&
            r.year === selected.year - 1 &&
            r.period_start?.slice(5) === selected.period_start?.slice(5) &&
            r.period_end?.slice(5) === selected.period_end?.slice(5),
        )
      : undefined;
  const [metric, setMetric] = useState<Metric>("turnover");
  const [chartView, setChartView] = useState<"trend" | "sankey" | "wages">(
    "trend",
  );
  const [exploreDismissed, setExploreDismissed] = useState(false);
  useEffect(() => {
    const dismissOnScroll = () => {
      if (window.scrollY > 48) {
        setExploreDismissed(true);
        window.removeEventListener("scroll", dismissOnScroll);
      }
    };
    dismissOnScroll();
    window.addEventListener("scroll", dismissOnScroll, { passive: true });
    return () => window.removeEventListener("scroll", dismissOnScroll);
  }, []);
  const [topic, setTopic] = useState(initialSection),
    [visited, setVisited] = useState<string[]>([initialSection]);
  useEffect(() => {
    setTopic(initialSection);
    setVisited((current) =>
      current.includes(initialSection) ? current : [...current, initialSection],
    );
    // Streamed loading shells do not contain the fragment target yet.
    if (window.location.hash === "#details") {
      const target = document.getElementById("details");
      if (!target) return;
      const scroll = () =>
        target.scrollIntoView({ behavior: "instant", block: "start" });
      scroll();
      // A short loading panel may not allow enough scroll until its data arrives.
      const observer = new ResizeObserver(scroll);
      observer.observe(target);
      const events = ["pointerdown", "wheel", "touchstart", "keydown"] as const;
      const stop = () => {
        observer.disconnect();
        events.forEach((event) => window.removeEventListener(event, stop));
        window.clearTimeout(timer);
      };
      events.forEach((event) =>
        window.addEventListener(event, stop, { passive: true }),
      );
      const timer = window.setTimeout(stop, 6000);
      return stop;
    }
  }, [initialSection]);
  const [modal, setModal] = useState<"facts" | null>(null),
    [sources, setSources] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null),
    opener = useRef<HTMLElement | null>(null);
  useLayoutEffect(() => {
    const popup = dialog.current;
    if (!popup) return;
    if (!modal) {
      popup.close();
      return;
    }
    const origin = opener.current?.getBoundingClientRect();
    popup.showModal();
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const bounds = popup.getBoundingClientRect();
    const x = origin
      ? origin.left + origin.width / 2 - bounds.left - bounds.width / 2
      : 0;
    const y = origin
      ? origin.top + origin.height / 2 - bounds.top - bounds.height / 2
      : 8;
    const scale = origin
      ? Math.max(0.12, Math.min(0.4, origin.width / bounds.width))
      : 0.96;
    const animation = popup.animate(
      [
        { opacity: 0, transform: `translate(${x}px, ${y}px) scale(${scale})` },
        { opacity: 1, transform: "translate(0, 0) scale(1)" },
      ],
      { duration: 260, easing: "cubic-bezier(0.16, 1, 0.3, 1)" },
    );
    return () => animation.cancel();
  }, [modal]);
  const openModal = (kind: "facts", button: HTMLElement) => {
    opener.current = button;
    setModal(kind);
  };
  const other = data.sections.filter(
    (s) =>
      s.id !== quarterSection &&
      s.id !== "eis_contracts" &&
      !(s.id === "eu_projects" && data.funding_count != null),
  );
  const contracts = data.sections.find((s) => s.id === "eis_contracts");
  const hasTaxes =
    taxes.length ||
    rating ||
    data.sections.some((s) => s.id === quarterSection && s.rows.length);
  const topics = [
    ["people", "Cilvēki"],
    ["graph", "Saistības"],
    ...(financials.length ? [["reports", "Gada pārskati"]] : []),
    ["competitors", "Konkurenti"],
    ...(c.address ? [["address", "Adrese"]] : []),
    ...(hasTaxes ? [["tax", "Nodokļi"]] : []),
    ...(contracts ? [["contracts", "Iepirkumi"]] : []),
    ...(data.funding_count ? [["funding", "Finansējums"]] : []),
    ...(other.length ? [["registry", "Reģistrs"]] : []),
  ];
  const entryPoints = [
    ...(c.industry &&
    financials.some(
      (report) =>
        ["UGP", "individual"].includes(report.type) &&
        report.currency === "EUR" &&
        report.period_start === `${report.year}-01-01` &&
        report.period_end === `${report.year}-12-31`,
    )
      ? [["competitors", "Salīdzināt ar nozari"]]
      : []),
    ...(financials.length && ["EUR", "LVL"].includes(currency)
      ? [["reports", "Pirms un pēc"]]
      : []),
    ...(data.funding_count ? [["funding", "Sekot publiskajai naudai"]] : []),
  ];
  const chooseTopic = (key: string, reveal = false) => {
    setTopic(key);
    setVisited((v) => (v.includes(key) ? v : [...v, key]));
    const url = new URL(window.location.href);
    url.searchParams.set("section", key);
    if (reveal) url.hash = "details";
    window.history.replaceState(null, "", url);
    if (reveal) {
      setExploreDismissed(true);
      requestAnimationFrame(() => {
        document.getElementById(`tab-${key}`)?.scrollIntoView({
          block: "nearest",
          inline: "nearest",
          behavior: "instant",
        });
        const details = document.getElementById("details");
        details?.focus({ preventScroll: true });
        details?.scrollIntoView({ block: "start", behavior: "instant" });
      });
    }
  };
  const facts: [string, string | null | undefined][] = [
    ["Pilns nosaukums", c.name],
    ["Reģistrācijas numurs", id],
    ...(vat
      ? ([
          ["PVN numurs", vat.number],
          ["PVN reģistrēts", date(vat.registered_on)],
          ...(vat.excluded_on ? [["PVN izslēgts", date(vat.excluded_on)]] : []),
        ] as [string, string][])
      : []),
    ["Juridiskā forma", c.legal_form],
    ["Reģistrēts", date(c.registered_on)],
    ["Juridiskā adrese", c.address],
    ["Reģistrs", c.register],
    ["SEPA identifikators", c.sepa],
    ...(c.terminated_on
      ? ([["Darbība izbeigta", date(c.terminated_on)]] as [string, string][])
      : []),
    ...(c.closed_on && /^\d{4}-\d{2}-\d{2}/.test(c.closed_on)
      ? ([["Slēgts", date(c.closed_on)]] as [string, string][])
      : []),
  ];
  const displayName = companyInsightName(c);
  return (
    <>
      <main className="centrs" id="main">
        <section className="centrs-opening">
          <div className="centrs-hero">
            <div className="centrs-meta">
              <span
                className={`centrs-company-status${c.status === "active" ? " active-status" : ""}`}
              >
                {c.status === "active" ? "Aktīvs" : "Neaktīvs"}
              </span>
              {vat && (
                <span>
                  {vat.active ? "PVN maksātājs" : "Izslēgts no PVN reģistra"}
                </span>
              )}
              <span>
                {id}
                <CopyButton
                  value={id}
                  label="Kopēt reģistrācijas numuru"
                  compact
                />
              </span>
            </div>
            <h1>{displayName}</h1>
            <div className="centrs-hero-bottom">
              <p>
                {c.address && (
                  <a
                    className="hero-address"
                    href={`?section=address#details`}
                    onClick={() => chooseTopic("address")}
                  >
                    {c.address}
                  </a>
                )}
                {c.industry && (
                  <>
                    {" "}
                    · {c.industry_label || `NACE ${c.industry}`}
                    {c.industry_label && <small> · NACE {c.industry}</small>}
                  </>
                )}
              </p>
              <div className="centrs-actions">
                <button
                  className="button"
                  onClick={(event) => openModal("facts", event.currentTarget)}
                >
                  Rekvizīti
                </button>
                <a className="button primary" href={`/compare?left=${id}`}>
                  Salīdzināt <ArrowUpRight size={15} />
                </a>
              </div>
            </div>
            {entryPoints.length > 0 && (
              <nav
                className={entryStyles.companyLinks}
                aria-label="Izpētīt uzņēmumu"
              >
                {entryPoints.map(([key, label]) => (
                  <a
                    key={key}
                    href={`?section=${key}#details`}
                    onClick={(event) => {
                      if (
                        event.metaKey ||
                        event.ctrlKey ||
                        event.shiftKey ||
                        event.altKey
                      )
                        return;
                      event.preventDefault();
                      chooseTopic(key, true);
                    }}
                  >
                    {label} <ArrowDown size={13} aria-hidden="true" />
                  </a>
                ))}
              </nav>
            )}
          </div>
          <section className="centrs-finance">
            <div className="section-title">
              <h2>Finanses</h2>
              <div className="centrs-controls">
                {selected && (
                  <span className="centrs-report-context">UR pārskats</span>
                )}
                {types.length > 1 && (
                  <Select
                    label="Pārskata veids"
                    value={type}
                    onValueChange={(v) => {
                      setType(v);
                      setYearId("");
                    }}
                    options={types.map((t) => ({
                      value: t,
                      label: reportLabel(t),
                    }))}
                  />
                )}{" "}
                {currencies.length > 1 && (
                  <Select
                    label="Valūta"
                    value={currency}
                    onValueChange={(v) => {
                      setCurrency(v);
                      setYearId("");
                    }}
                    options={currencies.map((t) => ({ value: t, label: t }))}
                  />
                )}{" "}
                {selected && (
                  <Select
                    label="Pārskata gads"
                    value={selected.id}
                    onValueChange={setYearId}
                    options={series.map((r) => ({
                      value: r.id,
                      label: periodCaption(r, series)
                        ? `${r.year} · ${periodCaption(r, series)}`
                        : String(r.year),
                    }))}
                  />
                )}
              </div>
            </div>
            {selected || wages.latest || wages.history.length ? (
              <div className="centrs-finance-layout">
                <div className="centrs-metrics">
                  {selected &&
                    metrics.map(([key, label]) => (
                      <button
                        key={key}
                        className="centrs-metric"
                        aria-pressed={chartView !== "wages" && metric === key}
                        onClick={() => {
                          setMetric(key);
                          setChartView("trend");
                        }}
                      >
                        <span>{label}</span>
                        <strong>
                          {number(selected[key])}
                          {key !== "employees" && selected[key] != null && (
                            <small>{selected.currency}</small>
                          )}
                        </strong>
                        <Change
                          report={selected}
                          previous={previous}
                          metric={key}
                        />
                      </button>
                    ))}
                  <CompanyWageMetric
                    point={wageForYear(wages, selected?.year)}
                    year={selected?.year}
                    selected={chartView === "wages" || !selected}
                    onSelect={() => setChartView("wages")}
                  />
                </div>
                <div className="centrs-chart-view">
                  {chartView === "wages" || !selected ? (
                    <CompanyWages wages={wages} year={selected?.year} />
                  ) : (
                    <>
                      <div
                        className="centrs-chart-switch"
                        role="group"
                        aria-label="Finanšu grafika veids"
                      >
                        <button
                          aria-pressed={chartView === "trend"}
                          onClick={() => setChartView("trend")}
                        >
                          Dinamika
                        </button>
                        <button
                          aria-pressed={chartView === "sankey"}
                          onClick={() => setChartView("sankey")}
                        >
                          Sankey
                        </button>
                      </div>
                      {chartView === "trend" ? (
                        <Trend
                          reports={series}
                          metric={metric}
                          selected={selected}
                        />
                      ) : (
                        <IncomeSankey report={selected} />
                      )}
                    </>
                  )}
                </div>
              </div>
            ) : (
              <p className="empty-inline">
                Šajā datu kopijā gada pārskati nav pieejami.
              </p>
            )}
          </section>
          <div className="centrs-summary">
            {selected && (
              <FinancialInsights
                left={{
                  name: displayName,
                  registrationNumber: id,
                  reports,
                  report: selected,
                }}
              />
            )}
            <a
              className="explore"
              href="#details"
              aria-label="Vairāk par uzņēmumu"
              aria-hidden={exploreDismissed}
              tabIndex={exploreDismissed ? -1 : 0}
              data-dismissed={exploreDismissed}
              onClick={() => setExploreDismissed(true)}
            >
              <ArrowDown size={22} aria-hidden="true" />
            </a>
          </div>
        </section>
        <section className="centrs-details" id="details" tabIndex={-1}>
          <nav
            className="centrs-topics"
            aria-label="Uzņēmuma dati"
            role="tablist"
          >
            {topics.map(([key, label]) => (
              <button
                key={key}
                role="tab"
                id={`tab-${key}`}
                aria-selected={topic === key}
                aria-controls={`panel-${key}`}
                tabIndex={topic === key ? 0 : -1}
                onClick={() => chooseTopic(key)}
                onKeyDown={(e) => {
                  if (
                    !["ArrowRight", "ArrowLeft", "Home", "End"].includes(e.key)
                  )
                    return;
                  e.preventDefault();
                  const i = topics.findIndex((t) => t[0] === key),
                    next =
                      e.key === "Home"
                        ? 0
                        : e.key === "End"
                          ? topics.length - 1
                          : (i +
                              (e.key === "ArrowRight" ? 1 : -1) +
                              topics.length) %
                            topics.length;
                  chooseTopic(topics[next][0]);
                  document.getElementById(`tab-${topics[next][0]}`)?.focus();
                }}
              >
                {label}
              </button>
            ))}
          </nav>
          {visited.map((key) => (
            <div
              key={key}
              role="tabpanel"
              id={`panel-${key}`}
              aria-labelledby={`tab-${key}`}
              hidden={topic !== key}
              className="centrs-panel"
            >
              {key === "people" && (
                <>
                  <div className="section-title">
                    <h2>Cilvēki un īpašnieki</h2>
                    <span>
                      {number(people.groups.length)}{" "}
                      {people.groups.length === 1 ? "ieraksts" : "ieraksti"}
                    </span>
                  </div>
                  <People groups={people.groups} />
                </>
              )}
              {key === "graph" && (
                <>
                  <h2 className="sr-only">Uzņēmuma saistības</h2>
                  <RelationshipGraph id={id} />
                </>
              )}
              {key === "reports" && (
                <>
                  <CompanyBeforeAfter
                    key={id}
                    company={id}
                    reportType={type}
                    currency={currency}
                  />
                  <ReportTable key={type} reports={reports} company={id} />
                  <div className="centrs-full-report">
                    <h2>Finanšu pārskats</h2>
                    <CompleteReports reports={financials} />
                  </div>
                </>
              )}
              {key === "tax" && (
                <>
                  <h2 className="sr-only">Nodokļi un nodarbinātība</h2>
                  <Taxes
                    taxes={taxes}
                    rating={rating}
                    quarterly={data.sections.find(
                      (s) => s.id === quarterSection,
                    )}
                  />
                </>
              )}
              {key === "contracts" && contracts && (
                <>
                  <div className="section-title">
                    <h2>Publiskie iepirkumi</h2>
                    <span>{number(contracts.rows.length)} ieraksti</span>
                  </div>
                  <p className="procurement-profile-link">
                    <Link href={`/procurement?company=${id}`}>
                      Meklēt šī uzņēmuma iepirkumu ierakstos
                    </Link>
                  </p>
                  <SupplementalSection section={contracts} company={id} />
                </>
              )}
              {key === "funding" && (
                <>
                  <div className={entryStyles.sectionIntro}>
                    <h2>Publiskā nauda · ES projekti</h2>
                    <p>
                      Atver projektu, lai redzētu tā finansējumu, maksājumus un
                      iesaistītos uzņēmumus.
                    </p>
                  </div>
                  <CompanyFunding company={id} />
                </>
              )}
              {key === "competitors" && (
                <CompetitorComparison company={c} reports={financials} />
              )}
              {key === "address" && <CompanyAddress company={id} />}
              {key === "registry" && <RegistryView sections={other} />}
            </div>
          ))}
        </section>
        <section className="centrs-sources">
          <button
            className="text-action source-toggle"
            aria-expanded={sources}
            aria-controls="sources-panel"
            onClick={() => setSources(!sources)}
          >
            Datu avoti un aktualitāte
          </button>
          <div id="sources-panel" hidden={!sources}>
            <DataSources
              sources={data.sources}
              snapshot={data.coverage.snapshot_at}
            />
            <Link
              className="text-action"
              href={`/data-corrections?company=${id}`}
            >
              Ziņot par kļūdu šajā profilā
            </Link>
          </div>
        </section>
      </main>
      <dialog
        className="centrs-dialog"
        aria-labelledby="dialog-title"
        ref={dialog}
        onCancel={() => setModal(null)}
        onClose={() => {
          setModal(null);
          opener.current?.focus({ preventScroll: true });
        }}
      >
        <div className="section-title">
          <h2 id="dialog-title">Rekvizīti</h2>
          <button
            className="text-action"
            onClick={() => setModal(null)}
            aria-label="Aizvērt"
          >
            <X size={20} />
          </button>
        </div>
        {modal === "facts" ? (
          <>
            <dl className="facts-list">
              {facts.map(([label, value]) => (
                <CopyableFact key={label} label={label} value={value || null} />
              ))}
            </dl>
            <div className="dialog-actions">
              <a
                className="text-action"
                href={`https://info.ur.gov.lv/#/legal-entity/${id}`}
                target="_blank"
                rel="noreferrer"
              >
                UR informācija <ArrowUpRight size={14} />
              </a>
              <CopyButton
                label="Kopēt rekvizītus"
                value={facts.map(([k, v]) => `${k}: ${v || "—"}`).join("\n")}
              />
            </div>
          </>
        ) : null}
      </dialog>
    </>
  );
}
