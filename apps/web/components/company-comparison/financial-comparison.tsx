import { useState } from "react";
import type { Profile } from "@shared/lib/types";
import { pairNotice } from "@shared/lib/company-pair";
import {
  CurrencySelect,
  KindSelect,
  YearSelect,
} from "@shared/components/company-comparison/report-selects";
import { useComparableReports } from "@shared/components/company-comparison/use-comparable-reports";
import { ViewSwitch } from "@/design/view-switch";
import ComparisonChart from "./comparison-chart";
import Conclusion from "./conclusion";
import { FinancialTable } from "./financial-table";

type View = "charts" | "table";

const views: { value: View; label: string }[] = [
  { value: "charts", label: "Grafiki" },
  { value: "table", label: "Tabula" },
];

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
  const notice = pairNotice(leftReport, rightReport, currency);
  const [view, setView] = useState<View>("charts");
  return (
    <section className="compare-section" aria-label="Finanšu salīdzinājums">
      <div className="compare-context">
        <span className="compare-context-label">Pārskata gads</span>
        <div className="compare-filters">
          <YearSelect selection={selection} />
          <KindSelect kind={kind} kinds={kinds} onChange={onKindChange} />
          {selection.currencies.length > 1 ? (
            <CurrencySelect selection={selection} />
          ) : (
            <span className="compare-report-kind">
              {currency !== "UNKNOWN" ? currency : ""}
            </span>
          )}
        </div>
      </div>
      <Conclusion
        left={left}
        right={right}
        leftReport={leftReport}
        rightReport={rightReport}
      />
      {notice && <p className="compare-note">{notice}</p>}
      <ViewSwitch
        label="Finanšu skats"
        options={views}
        value={view}
        onChange={setView}
      />
      {view === "charts" ? (
        <ComparisonChart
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
