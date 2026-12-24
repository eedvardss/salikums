import type { Profile } from "@shared/lib/types";
import type { ComparisonMetric } from "@shared/lib/comparison";
import { pairNotice } from "@shared/lib/company-pair";
import { companyInsightName } from "@shared/lib/financial-insights";
import {
  CurrencySelect,
  KindSelect,
  YearSelect,
} from "@shared/components/company-comparison/report-selects";
import PaneHeader from "../workbench/pane-header";
import { PaneNote } from "../workbench/pane-parts";
import { ComparisonChart } from "./comparison-chart";
import { Conclusion } from "./conclusion";
import { FinancialTable } from "./financial-table";
import { useComparableReports } from "@shared/components/company-comparison/use-comparable-reports";

/** Two companies' finances: the measure over the years, one year's figures and what follows from them. */
export function FinancialComparison({
  left,
  right,
  kind,
  kinds,
  onKindChange,
  metric,
}: {
  left: Profile;
  right: Profile;
  /** Individual or consolidated reports. */
  kind: string;
  kinds: string[];
  onKindChange: (kind: string) => void;
  metric: ComparisonMetric;
}) {
  const selection = useComparableReports(
    left.financials,
    right.financials,
    kind,
  );
  const { currency, year, leftReport, rightReport } = selection;
  const notice = pairNotice(leftReport, rightReport, currency);
  const names: [string, string] = [
    companyInsightName(left.company),
    companyInsightName(right.company),
  ];
  return (
    <>
      <PaneHeader title={names.join(" un ")}>
        <KindSelect kind={kind} kinds={kinds} onChange={onKindChange} />
        <CurrencySelect selection={selection} />
        <YearSelect selection={selection} />
      </PaneHeader>
      {notice && <PaneNote>{notice}</PaneNote>}
      <Conclusion
        left={left}
        right={right}
        leftReport={leftReport}
        rightReport={rightReport}
      />
      <ComparisonChart
        left={left}
        right={right}
        names={names}
        kind={kind}
        currency={currency}
        selectedYear={year}
        metric={metric}
      />
      <FinancialTable
        names={names}
        reports={[leftReport, rightReport]}
        kind={kind}
        year={year}
        currency={currency}
        metric={metric}
      />
    </>
  );
}
