"use client";
import {
  Suspense,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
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
import type { Financial, Profile } from "@/lib/types";
import {
  compactNumber,
  date,
  money,
  number,
  reportLabel,
  statusLabel,
} from "@/lib/format";
import {
  fullYear,
  isCalendarYearEurReport,
  periodCaption,
} from "@/lib/financial";
import { companyInsightName } from "@/lib/financial-insights";
import Select from "@/components/select";
import FinancialHighlights from "@/components/financial-highlights";
import RiskIndicator from "@/components/risk-indicator";
import PrintReportAction from "@/components/print-report";
import People from "@/components/people";
import RegistryView from "@/components/registry-view";
import IncomeSankey from "@/components/income-sankey";
import CompanyWages, { CompanyWageMetric } from "@/components/company-wages";
import { wageForYear } from "@/lib/wages";
import { currentMinWage, registerHighlights } from "@/lib/register-facts";
import { CompanyContacts, CompanyLogo } from "./company-web";
import CopyButton from "@/components/copy-button";
import CopyableFact from "@/components/copyable-fact";
import ScrollResults from "@/components/scroll-results";
import { Taxes, DataSources } from "@/components/supplemental-sections";
import { quarterSection } from "@/lib/supplemental";
import { companyTopics, registrySections } from "@/lib/company-topics";
import entryStyles from "./feature-entry-points.module.css";
import { useShownRows } from "./use-shown-rows";
import { animateDialogOpen } from "./dialog-motion";
import { useRecordCompanyView } from "./use-recent-companies";

// Detail tabs render on demand, so their code loads with the first visit.
const RelationshipGraph = dynamic(
  () => import("@/components/relationship-graph"),
);
const CompleteReports = dynamic(() => import("@/components/complete-reports"));
const CompetitorComparison = dynamic(
  () => import("@/components/competitor-comparison"),
);
const CompanyAddress = dynamic(() => import("@/components/company-address"));
const CompanyLicences = dynamic(() => import("@/components/company-licences"));
const CompanyIpRights = dynamic(() => import("@/components/company-ip-rights"));
const CompanyRuralSupport = dynamic(
  () => import("@/components/company-rural-support"),
);
const CompanyEnvironment = dynamic(
  () => import("@/components/company-environment"),
);
const CompanyStateAid = dynamic(() => import("@/components/company-state-aid"));
const CompanyRecords = dynamic(() => import("@/components/company-records"));
const CompanyVacancies = dynamic(
  () => import("@/components/company-vacancies"),
);
const CompanySanctions = dynamic(
  () => import("@/components/company-sanctions"),
);
const CompanyProcurement = dynamic(
  () => import("@/components/company-procurement"),
);
const CompanyConstruction = dynamic(
  () => import("@/components/company-construction"),
);
const Chronology = dynamic(() => import("@/components/chronology"));
const CompanyFunding = dynamic(() =>
  import("@/components/company-funding").then(
    (module) => module.CompanyFunding,
  ),
);

const metrics = [
  ["turnover", "Apgrozījums"],
  ["profit_after_tax", "Peļņa pēc nodokļiem"],
  ["assets", "Aktīvi"],
  ["employees", "Darbinieki"],
] as const;
type Metric = (typeof metrics)[number][0];
const compact = (n: number) => compactNumber(n, [1, 0, 0]);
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
  const { shown, hasMore, loadMore } = useShownRows(reports, [
    company,
    reports,
  ]);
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
        hasMore={hasMore}
        onLoadMore={loadMore}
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
            {shown.map((r) => (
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

export default function CompanyProfile({
  data,
  initialSection = "people",
}: {
  data: Profile;
  initialSection?: string;
}) {
  const { company, financials, people, taxes, vat, rating } = data,
    id = company.registration_number;
  const wages = data.wages || { latest: null, history: [] };
  const flags = registerHighlights(data.register_facts);
  const minWage = currentMinWage(data.register_facts?.items || []);
  useRecordCompanyView(id, company.name);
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
  // The tab bar, and its viewport top while a newly chosen panel replaces the old one.
  const topicsRef = useRef<HTMLElement>(null);
  const switchAnchor = useRef<number | null>(null);
  const [topic, setTopic] = useState(initialSection),
    [visited, setVisited] = useState<string[]>([initialSection]);
  // Panels stay mounted once opened, so returning to a tab keeps its state.
  const visit = (key: string) =>
    setVisited((current) =>
      current.includes(key) ? current : [...current, key],
    );
  // Apply a new server-provided section only once: effects re-run when React
  // reconnects this subtree, which must not undo a tab the visitor chose.
  const appliedSection = useRef(initialSection);
  useEffect(() => {
    if (appliedSection.current !== initialSection) {
      appliedSection.current = initialSection;
      setTopic(initialSection);
      visit(initialSection);
    }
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
  // After a tab switch keep the tab bar where it was; release the held height once the
  // new panel is as tall, after 1.5 s, or when the reader scrolls.
  useLayoutEffect(() => {
    const anchor = switchAnchor.current;
    switchAnchor.current = null;
    const nav = topicsRef.current;
    const details = document.getElementById("details");
    if (anchor === null || !nav || !details) return;
    const delta = nav.getBoundingClientRect().top - anchor;
    if (Math.abs(delta) > 1) window.scrollBy(0, delta);
    const held = parseFloat(details.style.minHeight) || 0;
    const panel = document.getElementById(`panel-${topic}`);
    let done = false;
    const release = () => {
      if (done) return;
      done = true;
      observer.disconnect();
      window.clearTimeout(timer);
      window.removeEventListener("wheel", release);
      window.removeEventListener("touchstart", release);
      details.style.minHeight = "";
    };
    const observer = new ResizeObserver(() => {
      if (panel && panel.offsetHeight + nav.offsetHeight >= held) release();
    });
    if (panel) observer.observe(panel);
    const timer = window.setTimeout(release, 1500);
    window.addEventListener("wheel", release, { passive: true });
    window.addEventListener("touchstart", release, { passive: true });
    return release;
  }, [topic]);
  // The tab strip fades at an edge only where more tabs hide, and keeps the chosen tab in view.
  useEffect(() => {
    const nav = topicsRef.current;
    if (!nav) return;
    const update = () => {
      const start = nav.scrollLeft > 2;
      const end = nav.scrollLeft + nav.clientWidth < nav.scrollWidth - 2;
      nav.dataset.fade = [start && "start", end && "end"]
        .filter(Boolean)
        .join(" ");
    };
    update();
    nav.addEventListener("scroll", update, { passive: true });
    const observer = new ResizeObserver(update);
    observer.observe(nav);
    return () => {
      nav.removeEventListener("scroll", update);
      observer.disconnect();
    };
  }, [data]);
  useEffect(() => {
    const nav = topicsRef.current;
    const tab = document.getElementById(`tab-${topic}`);
    if (!nav || !tab) return;
    const left = tab.offsetLeft - 28;
    const right = tab.offsetLeft + tab.offsetWidth + 28 - nav.clientWidth;
    const target =
      left < nav.scrollLeft ? left : right > nav.scrollLeft ? right : null;
    if (target !== null)
      nav.scrollTo({
        left: target,
        behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
          ? "auto"
          : "smooth",
      });
  }, [topic]);
  // Report preselected in the full statement when a highlight's source is opened.
  const [reportFocus, setReportFocus] = useState<string>();
  const [factsOpen, setFactsOpen] = useState(false),
    [sources, setSources] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null),
    opener = useRef<HTMLElement | null>(null);
  useLayoutEffect(() => {
    const popup = dialog.current;
    if (!popup) return;
    if (!factsOpen) {
      popup.close();
      return;
    }
    const origin = opener.current?.getBoundingClientRect();
    popup.showModal();
    const width = popup.getBoundingClientRect().width;
    return animateDialogOpen(popup, origin, {
      scale: origin
        ? Math.max(0.12, Math.min(0.4, origin.width / width))
        : 0.96,
      duration: 260,
    });
  }, [factsOpen]);
  const other = registrySections(data);
  const contracts = data.sections.find((s) => s.id === "eis_contracts");
  const topics = companyTopics(data);
  const entryPoints = [
    ...(company.industry && financials.some(isCalendarYearEurReport)
      ? [["competitors", "Salīdzināt ar nozari"]]
      : []),
    ...(data.funding_count ? [["funding", "Sekot publiskajai naudai"]] : []),
  ];
  const chooseTopic = (key: string, reveal = false) => {
    const nav = topicsRef.current;
    const details = document.getElementById("details");
    if (!reveal && nav && details && key !== topic) {
      // A new panel often renders short first; hold the page height so the browser
      // does not clamp the scroll position and throw the reader upwards.
      switchAnchor.current = nav.getBoundingClientRect().top;
      details.style.minHeight = `${details.offsetHeight}px`;
    }
    setTopic(key);
    visit(key);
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
    ["Pilns nosaukums", company.name],
    ["Reģistrācijas numurs", id],
    ...(vat
      ? ([
          ["PVN numurs", vat.number],
          ["PVN reģistrēts", date(vat.registered_on)],
          ...(vat.excluded_on ? [["PVN izslēgts", date(vat.excluded_on)]] : []),
        ] as [string, string][])
      : []),
    ["Juridiskā forma", company.legal_form],
    ["Reģistrēts", date(company.registered_on)],
    ["Juridiskā adrese", company.address],
    ["Reģistrs", company.register],
    ["SEPA identifikators", company.sepa],
    ...(company.terminated_on
      ? ([["Darbība izbeigta", date(company.terminated_on)]] as [
          string,
          string,
        ][])
      : []),
    ...(company.closed_on && /^\d{4}-\d{2}-\d{2}/.test(company.closed_on)
      ? ([["Slēgts", date(company.closed_on)]] as [string, string][])
      : []),
  ];
  const displayName = companyInsightName(company);
  return (
    <>
      <main className="centrs" id="main">
        <section className="centrs-opening">
          <div className="centrs-hero">
            <div className="centrs-meta">
              <span
                className={`centrs-company-status${company.status === "active" ? " active-status" : ""}`}
              >
                {statusLabel(company.status)}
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
            <CompanyLogo url={data.web_presence?.icon_url} />
            <h1>{displayName}</h1>
            <div className="centrs-hero-bottom">
              <p>
                {company.address && (
                  <a
                    className="hero-address"
                    href={`?section=address#details`}
                    onClick={() => chooseTopic("address")}
                  >
                    {company.address}
                  </a>
                )}
                {company.industry && (
                  <>
                    {" "}
                    · {company.industry_label || `NACE ${company.industry}`}
                    {company.industry_label && (
                      <small> · NACE {company.industry}</small>
                    )}
                  </>
                )}
              </p>
              <CompanyContacts presence={data.web_presence} />
              <div className="centrs-actions">
                <button
                  className="button"
                  onClick={(event) => {
                    opener.current = event.currentTarget;
                    setFactsOpen(true);
                  }}
                >
                  Rekvizīti
                </button>
                <PrintReportAction
                  data={data}
                  facts={facts}
                  series={series}
                  selected={selected}
                />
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
                    minWage={minWage}
                    year={selected?.year}
                    selected={chartView === "wages" || !selected}
                    onSelect={() => setChartView("wages")}
                  />
                </div>
                <div className="centrs-chart-view">
                  {chartView === "wages" || !selected ? (
                    <CompanyWages
                      wages={wages}
                      year={selected?.year}
                      minWage={minWage}
                    />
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
            <div className="centrs-summary-main">
              {(selected || flags.length > 0) && (
                <FinancialHighlights
                  selected={selected}
                  flags={flags}
                  onOpenRecords={() => chooseTopic("records", true)}
                  reports={series}
                  onOpenReport={(reportId) => {
                    setReportFocus(reportId);
                    chooseTopic("reports", true);
                  }}
                />
              )}
              <RiskIndicator
                data={data}
                selected={selected}
                onOpenReport={(reportId) => {
                  setReportFocus(reportId);
                  chooseTopic("reports", true);
                }}
                onOpenSection={(key) => chooseTopic(key, true)}
              />
            </div>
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
            ref={topicsRef}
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
              {/* A panel that is still loading suspends here, not to the page's loading
                  screen, which would collapse the page and scroll the reader to the top. */}
              <Suspense
                fallback={
                  <p className="centrs-panel-loading" role="status">
                    Ielādē…
                  </p>
                }
              >
                {key === "people" && (
                  <>
                    <div className="section-title">
                      <h2>Cilvēki un īpašnieki</h2>
                    </div>
                    <People
                      groups={people.groups}
                      withheld={people.withheld}
                      company={id}
                    />
                  </>
                )}
                {key === "graph" && (
                  <>
                    <h2 className="sr-only">Uzņēmuma saistības</h2>
                    <RelationshipGraph id={id} />
                  </>
                )}
                {key === "chronology" && (
                  <Chronology
                    endpoint={`/api/v1/companies/${id}/chronology`}
                    subject="company"
                  />
                )}
                {key === "reports" && (
                  <>
                    <ReportTable key={type} reports={reports} company={id} />
                    <div className="centrs-full-report">
                      <h2>Finanšu pārskats</h2>
                      <CompleteReports
                        key={reportFocus}
                        reports={financials}
                        initialId={reportFocus}
                      />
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
                {key === "contracts" && (
                  <CompanyProcurement company={id} contracts={contracts} />
                )}
                {key === "construction" && <CompanyConstruction company={id} />}
                {key === "funding" && <CompanyFunding company={id} />}
                {key === "competitors" && (
                  <CompetitorComparison
                    company={company}
                    reports={financials}
                  />
                )}
                {key === "address" && <CompanyAddress company={id} />}
                {key === "licences" && <CompanyLicences company={id} />}
                {key === "trademarks" && <CompanyIpRights company={id} />}
                {key === "rural" && <CompanyRuralSupport company={id} />}
                {key === "environment" && <CompanyEnvironment company={id} />}
                {key === "state-aid" && <CompanyStateAid company={id} />}
                {key === "records" && <CompanyRecords company={id} />}
                {key === "vacancies" && <CompanyVacancies company={id} />}
                {key === "sanctions" && <CompanySanctions company={id} />}
                {key === "registry" && <RegistryView sections={other} />}
              </Suspense>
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
        onCancel={() => setFactsOpen(false)}
        onClose={() => {
          setFactsOpen(false);
          opener.current?.focus({ preventScroll: true });
        }}
      >
        <div className="section-title">
          <h2 id="dialog-title">Rekvizīti</h2>
          <button
            className="text-action"
            onClick={() => setFactsOpen(false)}
            aria-label="Aizvērt"
          >
            <X size={20} />
          </button>
        </div>
        {factsOpen ? (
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
