"use client";
import { useState, type CSSProperties } from "react";
import Link from "next/link";
import type { Company, Financial } from "../lib/types";
import { isCalendarYearEurReport } from "../lib/financial";
import { comparisonUrl } from "../lib/comparison";
import { IndustryFilters } from "./competitor-comparison/industry-filters";
import ScrollResults from "./scroll-results";
import { PeerSummary } from "./peer-benchmarks";
import { ComparisonMethod } from "./competitor-comparison/comparison-method";
import { CompetitorTable } from "./competitor-comparison/competitor-table";
import { useIndustryComparison } from "./competitor-comparison/use-industry-comparison";
import IndustryRatios from "./industry-ratios";
import { TabTitle } from "./company-tab-ui";
import {
  classes,
  LinkText,
  TableFrame,
  ViewSwitch,
} from "@design/competitor-comparison";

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
    <section className={classes.comparison} aria-labelledby="competitor-title">
      <TabTitle
        id="competitor-title"
        actions={
          <IndustryFilters
            query={query}
            years={years}
            canWiden={industry.length > 2}
            onChange={change}
          />
        }
      >
        Salīdzinājums ar nozari
      </TabTitle>
      {result && !stale && !result.reason && result.benchmarks && (
        <PeerSummary result={result} data={result.benchmarks} sort={sort} />
      )}
      <div className={classes.toolbar}>
        {year != null && (
          <ViewSwitch
            label="Nozares salīdzinājuma skats"
            value={view}
            onChange={setView}
            options={[
              { value: "list", label: "Uzņēmumi" },
              { value: "ratios", label: "Rādītāji" },
            ]}
          />
        )}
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
        className={classes.panel}
        style={
          {
            "--reserved-result-height": `${comparison.reservedHeight}px`,
          } as CSSProperties
        }
      >
        <ScrollResults
          label="Uzņēmumu salīdzinājuma tabula"
          className={classes.scroll}
          hasMore={comparison.hasMore}
          loading={busy}
          error={comparison.error}
          resetKey={comparison.queryKey}
          onLoadMore={comparison.loadMore}
        >
          <div
            className={classes.content}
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
                <TableFrame waiting={!result && busy}>
                  <CompetitorTable
                    id={id}
                    result={result}
                    order={query}
                    busy={busy}
                    onSort={change}
                  />
                </TableFrame>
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
      <div className={classes.footer} style={belowListStyle} {...staleProps}>
        <Link className="text-action" href={comparisonUrl(id)}>
          <LinkText>Salīdzināt ar citu uzņēmumu</LinkText>
        </Link>
        {result && (
          <Link
            className="text-action"
            href={`/companies?industry=${result.industry}&year=${result.year}`}
          >
            <LinkText>Visi nozares uzņēmumi</LinkText>
          </Link>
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
      className={classes.filter}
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
