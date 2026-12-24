import type { Financial, Profile } from "@shared/lib/types";
import { reportLabel } from "@shared/lib/format";
import { companyInsightName } from "@shared/lib/financial-insights";
import Select from "@shared/components/select";
import PaneHeader from "../workbench/pane-header";
import { PaneNote } from "../workbench/pane-parts";
import { ComparisonChart } from "./comparison-chart";
import { Conclusion } from "./conclusion";
import { FinancialTable } from "./financial-table";
import type { MeasureKey } from "./measures";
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

/** Two companies' finances: the measure over the years, one year's figures and what follows from them. */
export function FinancialComparison({
  left,
  right,
  kind,
  kinds,
  onKindChange,
  measureKey,
}: {
  left: Profile;
  right: Profile;
  /** Individual or consolidated reports. */
  kind: string;
  kinds: string[];
  onKindChange: (kind: string) => void;
  measureKey: MeasureKey;
}) {
  const selection = useComparableReports(
    left.financials,
    right.financials,
    kind,
  );
  const { currency, year, leftReport, rightReport } = selection;
  const names: [string, string] = [
    companyInsightName(left.company),
    companyInsightName(right.company),
  ];
  return (
    <>
      <PaneHeader title={names.join(" un ")}>
        <ReportFilters
          selection={selection}
          kind={kind}
          kinds={kinds}
          onKindChange={onKindChange}
        />
      </PaneHeader>
      {!(leftReport && rightReport) ? (
        <PaneNote>
          Izvēlētajā periodā nav abu uzņēmumu pārskatu {currency} valūtā.
        </PaneNote>
      ) : (
        !samePeriod(leftReport, rightReport) && (
          <PaneNote>
            Pārskatu periodi atšķiras vai nav norādīti; kopējs secinājums nav
            pieejams.
          </PaneNote>
        )
      )}
      <Conclusion
        left={insightSubject(left, leftReport)}
        right={insightSubject(right, rightReport)}
      />
      <ComparisonChart
        left={left}
        right={right}
        names={names}
        kind={kind}
        currency={currency}
        selectedYear={year}
        measureKey={measureKey}
      />
      <FinancialTable
        names={names}
        reports={[leftReport, rightReport]}
        kind={kind}
        year={year}
        currency={currency}
        measureKey={measureKey}
      />
    </>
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
    <>
      {kinds.length > 1 && (
        <Select
          label="Pārskata veids"
          value={kind}
          options={kinds.map((k) => ({ value: k, label: reportLabel(k) }))}
          onValueChange={onKindChange}
        />
      )}
      {currencies.length > 1 && (
        <Select
          label="Salīdzinājuma valūta"
          value={currency}
          options={currencies.map((c) => ({ value: c, label: c }))}
          onValueChange={selection.chooseCurrency}
        />
      )}
      {years.length > 0 && (
        <Select
          label="Salīdzinājuma gads"
          value={String(year)}
          options={years.map((y) => ({ value: String(y), label: String(y) }))}
          onValueChange={(y) => selection.chooseYear(Number(y))}
        />
      )}
    </>
  );
}
