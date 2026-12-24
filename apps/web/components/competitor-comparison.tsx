"use client";
import { useState, type CSSProperties } from "react";
import type { Company, Financial } from "@shared/lib/types";
import { isCalendarYearEurReport } from "@shared/lib/financial";
import { comparisonUrl } from "@shared/lib/comparison";
import { IndustryFilters } from "./competitor-comparison/industry-filters";
import ScrollResults from "./scroll-results";
import { PeerSummary } from "@shared/components/peer-benchmarks";
import { ComparisonMethod } from "@shared/components/competitor-comparison/comparison-method";
import { CompetitorTable } from "./competitor-comparison/competitor-table";
import { useIndustryComparison } from "@shared/components/competitor-comparison/use-industry-comparison";
import IndustryRatios from "./industry-ratios";
import layout from "./competitor-comparison.module.css";

type View = "list" | "ratios";

/** The company among its industry peers: a ranked list, or ratio distributions. */
export default function CompetitorComparison({
  company,
  reports,
}: {
  company: Company;
  reports: Financial[];
}) {
  const id = company.registration_number;
  const comparableReports = reports.filter(isCalendarYearEurReport);
  const years = [...new Set(comparableReports.map((r) => r.year))].sort(
    (a, b) => b - a,
  );
  const comparison = useIndustryComparison(id, years[0]);
  const { query, change, result, stale, busy } = comparison;
  const { year, scope, sort, similar } = query;
  const [view, setView] = useState<View>("list");
  const industry = (company.industry || "").replaceAll(".", "");
  const ownTurnover =
    (!stale ? result?.company.turnover : null) ??
    comparableReports.find((r) => r.year === year)?.turnover;
  // Results of an earlier selection keep their space but cannot be seen or used.
  const staleProps = {
    "aria-hidden": stale || undefined,
    inert: stale || undefined,
  };
  const belowListStyle: CSSProperties = {
    visibility: stale ? "hidden" : undefined,
    display: view === "ratios" ? "none" : undefined,
  };
  return (
    <section
      className="competitor-comparison"
      aria-labelledby="competitor-title"
    >
      <div className="section-title">
        <h2 id="competitor-title">Salīdzinājums ar nozari</h2>
        <IndustryFilters
          query={query}
          years={years}
          canWiden={industry.length > 2}
          onChange={change}
        />
      </div>
      {result && !stale && !result.reason && result.benchmarks && (
        <PeerSummary result={result} data={result.benchmarks} sort={sort} />
      )}
      <div className={layout.toolbar}>
        {year != null && <ViewSwitch view={view} onChange={setView} />}
        <SimilarTurnoverFilter
          checked={similar}
          available={ownTurnover != null && ownTurnover > 0}
          busy={busy}
          onChange={(checked) => change({ similar: checked })}
        />
        <span role="status" className="sr-only">
          {busy && view === "list" ? "Ielādē…" : ""}
        </span>
      </div>
      {view === "ratios" && year != null && (
        <IndustryRatios id={id} year={year} scope={scope} similar={similar} />
      )}
      <div
        ref={comparison.panel}
        hidden={view === "ratios"}
        className={layout.panel}
        style={
          {
            "--reserved-result-height": `${comparison.reservedHeight}px`,
          } as CSSProperties
        }
      >
        <ScrollResults
          label="Uzņēmumu salīdzinājuma tabula"
          className="competitor-results-scroll"
          hasMore={comparison.hasMore}
          loading={busy}
          error={comparison.error}
          resetKey={comparison.queryKey}
          onLoadMore={comparison.loadMore}
        >
          <div
            className="competitor-result-content"
            style={{ visibility: stale ? "hidden" : undefined }}
            {...staleProps}
          >
            {!year ? (
              <p className="empty-inline">
                Nav salīdzināmu individuālo gada pārskatu.
              </p>
            ) : result?.reason === "missing_industry" ? (
              <p className="empty-inline">
                Nav nozares koda automātiskai atlasei. Uzņēmumu vari izvēlēties
                pats.
              </p>
            ) : (
              <>
                <span className="competitor-scroll-hint" aria-hidden="true">
                  Ritini horizontāli ↔
                </span>
                <div className="competitor-table-scroll">
                  <CompetitorTable
                    id={id}
                    result={result}
                    order={query}
                    busy={busy}
                    onSort={change}
                  />
                </div>
                {!result && busy && (
                  <div className="competitor-loading" aria-hidden="true" />
                )}
                {result && !result.items.length && (
                  <p className="empty-inline">
                    {similar
                      ? "Šajā apgrozījuma diapazonā nav citu uzņēmumu."
                      : "Šajā nozarē un gadā nav citu uzņēmumu ar salīdzināmiem pārskatiem."}
                  </p>
                )}
              </>
            )}
          </div>
        </ScrollResults>
      </div>
      {view === "list" && comparison.capped && (
        <p className="empty-inline">
          Lai skatītu pārējos uzņēmumus, precizē nozari vai apgrozījuma filtru.
        </p>
      )}
      <div className="competitor-footer" style={belowListStyle} {...staleProps}>
        <a className="text-action" href={comparisonUrl(id)}>
          Salīdzināt ar citu uzņēmumu ↗
        </a>
        {result && (
          <a
            className="text-action"
            href={`/companies?industry=${result.industry}&year=${result.year}`}
          >
            Visi nozares uzņēmumi ↗
          </a>
        )}
      </div>
      {result && (
        <div style={belowListStyle} {...staleProps}>
          <ComparisonMethod
            result={result}
            year={year}
            scope={comparison.resultScope}
          />
        </div>
      )}
    </section>
  );
}

function ViewSwitch({
  view,
  onChange,
}: {
  view: View;
  onChange: (view: View) => void;
}) {
  return (
    <div
      className="comparison-view"
      role="group"
      aria-label="Nozares salīdzinājuma skats"
    >
      <button
        type="button"
        aria-pressed={view === "list"}
        onClick={() => onChange("list")}
      >
        Uzņēmumi
      </button>
      <button
        type="button"
        aria-pressed={view === "ratios"}
        onClick={() => onChange("ratios")}
      >
        Rādītāji
      </button>
    </div>
  );
}

function SimilarTurnoverFilter({
  checked,
  available,
  busy,
  onChange,
}: {
  checked: boolean;
  /** Needs a positive turnover of this company to compare with. */
  available: boolean;
  busy: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <label
      title={
        available
          ? "Apgrozījums 50–200% no šī uzņēmuma apgrozījuma."
          : "Filtram vajadzīgs šī uzņēmuma pozitīvs apgrozījums."
      }
    >
      <input
        type="checkbox"
        checked={checked}
        disabled={(!available && !checked) || busy}
        onChange={(e) => onChange(e.target.checked)}
      />{" "}
      Līdzīgs apgrozījums
      {checked && <span>50–200%</span>}
    </label>
  );
}
