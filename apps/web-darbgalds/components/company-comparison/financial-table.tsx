import type { Financial } from "@shared/lib/types";
import type { ComparisonMetric } from "@shared/lib/comparison";
import { isLoss, measureAmount, measureLabels } from "@shared/lib/company-pair";
import { date, number, reportLabel } from "@shared/lib/format";
import PaneHeader from "../workbench/pane-header";
import { PaneNote } from "../workbench/pane-parts";
import { measures } from "./measures";
import PairTable, { type PairRow } from "./pair-table";

type Reports = [Financial | undefined, Financial | undefined];

function measureRow(key: ComparisonMetric, reports: Reports): PairRow {
  const amounts = reports.map((report) => measureAmount(report, key));
  return {
    label: measureLabels[key],
    values: amounts.map((value) => number(value)) as PairRow["values"],
    negative: amounts.map((value) => isLoss(key, value)) as PairRow["negative"],
  };
}

/** The two reports' key figures side by side. */
export function FinancialTable({
  names,
  reports,
  kind,
  year,
  currency,
  metric,
}: {
  names: [string, string];
  /** The companies' reports, in the same order; undefined where there is none. */
  reports: Reports;
  kind: string;
  year: number | undefined;
  currency: string;
  metric: ComparisonMetric;
}) {
  const period: PairRow = {
    label: "Pārskata periods",
    values: reports.map((report) =>
      report
        ? `${date(report.period_start)}–${date(report.period_end)}`
        : `${year}. gada pārskats nav pieejams`,
    ) as PairRow["values"],
  };
  const missing = reports.some((report) =>
    measures.some((key) => measureAmount(report, key) === null),
  );
  return (
    <section>
      <PaneHeader
        level={2}
        title={`${year}. gada rādītāji`}
        meta={`${reportLabel(kind)} · ${currency}`}
      />
      <PairTable
        figures
        caption={`${reportLabel(kind)} pārskati, ${year}. gads`}
        names={names}
        rows={[
          ...measures.map((key) => ({
            ...measureRow(key, reports),
            current: key === metric,
          })),
          period,
        ]}
      />
      {missing && <PaneNote>— nozīmē, ka dati nav pieejami.</PaneNote>}
    </section>
  );
}
