import type { Financial, Profile } from "@shared/lib/types";
import type { ComparisonMetric } from "@shared/lib/comparison";
import {
  isLoss,
  measureAmount,
  measureLabels,
  measureText,
} from "@shared/lib/company-pair";
import { date, reportLabel } from "@shared/lib/format";
import { companyInsightName } from "@shared/lib/financial-insights";

const metrics: ComparisonMetric[] = [
  "turnover",
  "profit_after_tax",
  "extraordinary_dividends",
  "profit",
  "assets",
  "equity",
  "liabilities",
  "current_assets",
  "current_liabilities",
  "cash",
  "employees",
];

/** The two reports' key figures side by side. */
export function FinancialTable({
  companies,
  reports,
  kind,
  year,
}: {
  companies: [Profile, Profile];
  /** The companies' reports, in the same order; undefined where there is none. */
  reports: [Financial | undefined, Financial | undefined];
  kind: string;
  year: number | undefined;
}) {
  return (
    <>
      <table className="compare-table">
        <caption className="sr-only">
          {reportLabel(kind)} pārskati, {year}. gads
        </caption>
        <colgroup>
          <col />
          <col />
          <col />
        </colgroup>
        <thead>
          <tr>
            <th scope="col">
              <span className="sr-only">Rādītājs</span>
            </th>
            {companies.map((p) => (
              <th scope="col" key={p.company.registration_number}>
                {companyInsightName(p.company)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          <tr className="compare-period">
            <th scope="row">Pārskata periods</th>
            {reports.map((r, i) => (
              <td key={i}>
                {r ? (
                  <>
                    {date(r.period_start)}–{date(r.period_end)}
                  </>
                ) : (
                  <span>{year}. gada pārskats nav pieejams</span>
                )}
              </td>
            ))}
          </tr>
          {metrics.map((metric) => (
            <tr key={metric}>
              <th scope="row">{measureLabels[metric]}</th>
              {reports.map((report, i) => (
                <MetricCell key={i} metric={metric} report={report} />
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {reports.some((report) =>
        metrics.some((metric) => measureAmount(report, metric) === null),
      ) && <p className="compare-footnote">— Dati nav pieejami.</p>}
    </>
  );
}

function MetricCell({
  metric,
  report,
}: {
  metric: ComparisonMetric;
  report: Financial | undefined;
}) {
  const amount = measureAmount(report, metric);
  return (
    <td className={isLoss(metric, amount) ? "negative" : ""}>
      {measureText(metric, amount, report?.currency)}
    </td>
  );
}
