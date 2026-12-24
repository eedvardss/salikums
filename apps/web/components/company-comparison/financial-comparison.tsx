import { useState } from "react";
import type { Financial, Profile } from "@shared/lib/types";
import { reportLabel } from "@shared/lib/format";
import { companyInsightName } from "@shared/lib/financial-insights";
import Select from "@shared/components/select";
import ComparisonCharts from "../comparison-charts";
import FinancialInsights from "../financial-insights";
import { FinancialTable } from "./financial-table";
import { useComparableReports } from "@shared/components/company-comparison/use-comparable-reports";

const insightSubject = (profile: Profile, report?: Financial) => ({
  name: companyInsightName(profile.company),
  registrationNumber: profile.company.registration_number,
  reports: profile.financials,
  report,
});

const samePeriod = (a: Financial, b: Financial) =>
  a.period_start &&
  a.period_end &&
  a.period_start === b.period_start &&
  a.period_end === b.period_end;

/** Two companies' finances: a conclusion, then charts over the years or a table of one year. */
export function FinancialComparison({
  left,
  right,
  kind,
  onKindChange,
  kinds,
}: {
  left: Profile;
  right: Profile;
  /** Individual or consolidated reports. */
  kind: string;
  kinds: string[];
  onKindChange: (kind: string) => void;
}) {
  const selection = useComparableReports(
    left.financials,
    right.financials,
    kind,
  );
  const { currency, year, leftReport, rightReport } = selection;
  const [view, setView] = useState<"charts" | "table">("charts");
  return (
    <section className="compare-section" aria-label="Finanšu salīdzinājums">
      <div className="compare-context">
        <span className="compare-context-label">Pārskata gads</span>
        <ReportFilters
          selection={selection}
          kind={kind}
          kinds={kinds}
          onKindChange={onKindChange}
        />
      </div>
      <FinancialInsights
        left={insightSubject(left, leftReport)}
        right={insightSubject(right, rightReport)}
      />
      {leftReport && rightReport ? (
        !samePeriod(leftReport, rightReport) && (
          <p className="compare-note">
            Pārskatu periodi atšķiras vai nav norādīti; kopējs secinājums nav
            pieejams.
          </p>
        )
      ) : (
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
        <FinancialTable
          companies={[left, right]}
          reports={[leftReport, rightReport]}
          kind={kind}
          year={year}
        />
      )}
    </section>
  );
}

function ReportFilters({
  selection,
  kind,
  kinds,
  onKindChange,
}: {
  selection: ReturnType<typeof useComparableReports>;
  kind: string;
  kinds: string[];
  onKindChange: (kind: string) => void;
}) {
  const { years, year, currencies, currency } = selection;
  return (
    <div className="compare-filters">
      {years.length > 0 && (
        <Select
          label="Salīdzinājuma gads"
          value={String(year)}
          options={years.map((y) => ({
            value: String(y),
            label: String(y),
          }))}
          onValueChange={(y) => selection.chooseYear(Number(y))}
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
          onValueChange={selection.chooseCurrency}
        />
      ) : (
        <span className="compare-report-kind">
          {currency !== "UNKNOWN" ? currency : ""}
        </span>
      )}
    </div>
  );
}
