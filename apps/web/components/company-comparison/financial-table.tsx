import type { Financial, Profile } from "@shared/lib/types";
import { date, money, number, reportLabel } from "@shared/lib/format";
import { companyInsightName } from "@shared/lib/financial-insights";

const metrics: { key: keyof Financial; label: string; unit?: "people" }[] = [
  { key: "turnover", label: "Apgrozījums" },
  { key: "profit_after_tax", label: "Peļņa pēc nodokļiem" },
  { key: "extraordinary_dividends", label: "Ārkārtas dividendes" },
  { key: "profit", label: "Pārskata gada peļņa / zaudējumi" },
  { key: "assets", label: "Aktīvi" },
  { key: "equity", label: "Pašu kapitāls" },
  { key: "liabilities", label: "Saistības" },
  { key: "current_assets", label: "Apgrozāmie līdzekļi" },
  { key: "current_liabilities", label: "Īstermiņa saistības" },
  { key: "cash", label: "Nauda" },
  { key: "employees", label: "Darbinieki", unit: "people" },
];

type Metric = (typeof metrics)[number];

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
            <tr key={metric.key}>
              <th scope="row">{metric.label}</th>
              {reports.map((report, i) => (
                <MetricCell key={i} metric={metric} report={report} />
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {reports.some((report) =>
        metrics.some((metric) => report?.[metric.key] == null),
      ) && <p className="compare-footnote">— Dati nav pieejami.</p>}
    </>
  );
}

function MetricCell({
  metric,
  report,
}: {
  metric: Metric;
  report: Financial | undefined;
}) {
  const value = report?.[metric.key];
  const amount = typeof value === "number" ? value : null;
  const isProfit = metric.key === "profit" || metric.key === "profit_after_tax";
  return (
    <td className={isProfit && amount !== null && amount < 0 ? "negative" : ""}>
      {metric.unit === "people"
        ? number(amount)
        : money(amount, report?.currency)}
    </td>
  );
}
