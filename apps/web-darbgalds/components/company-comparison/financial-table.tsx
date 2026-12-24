import type { Financial } from "@shared/lib/types";
import { date, number, reportLabel } from "@shared/lib/format";
import PaneHeader from "../workbench/pane-header";
import { PaneNote } from "../workbench/pane-parts";
import { measures, type MeasureKey } from "./measures";
import PairTable, { type PairRow } from "./pair-table";

type Reports = [Financial | undefined, Financial | undefined];

const amount = (report: Financial | undefined, key: MeasureKey) => {
  const value = report?.[key];
  return typeof value === "number" ? value : null;
};

const isProfit = (key: MeasureKey) =>
  key === "profit" || key === "profit_after_tax";

function measureRow(
  { key, label }: (typeof measures)[number],
  reports: Reports,
): PairRow {
  const amounts = reports.map((report) => amount(report, key));
  return {
    label,
    values: amounts.map((value) => number(value)) as PairRow["values"],
    negative: amounts.map(
      (value) => isProfit(key) && (value ?? 0) < 0,
    ) as PairRow["negative"],
  };
}

/** The two reports' key figures side by side. */
export function FinancialTable({
  names,
  reports,
  kind,
  year,
  currency,
  measureKey,
}: {
  names: [string, string];
  /** The companies' reports, in the same order; undefined where there is none. */
  reports: Reports;
  kind: string;
  year: number | undefined;
  currency: string;
  measureKey: MeasureKey;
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
    measures.some(({ key }) => amount(report, key) === null),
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
          ...measures.map((measure) => ({
            ...measureRow(measure, reports),
            current: measure.key === measureKey,
          })),
          period,
        ]}
      />
      {missing && <PaneNote>— nozīmē, ka dati nav pieejami.</PaneNote>}
    </section>
  );
}
