import { Download } from "lucide-react";
import type { Financial } from "@shared/lib/types";
import { money, number } from "@shared/lib/format";
import { periodCaption } from "@shared/lib/financial";
import ScrollResults from "@shared/components/scroll-results";
import { TabTitle } from "@shared/components/company-tab-ui";
import { useShownRows } from "@shared/components/use-shown-rows";
import table from "../workbench/table.module.css";

const amounts = [
  ["turnover", "Apgrozījums"],
  ["profit_after_tax", "Peļņa pēc nodokļiem"],
  ["profit", "Pārskata gada peļņa"],
  ["assets", "Aktīvi"],
] as const;

/** "Gada pārskati": the key figures of every report of one type, with a CSV download. */
export function ReportTable({
  reports,
  company,
}: {
  reports: Financial[];
  company: string;
}) {
  const { shown, hasMore, loadMore } = useShownRows(reports, [
    company,
    reports,
  ]);
  return (
    <>
      <TabTitle
        actions={
          <a
            className="button"
            href={`/api/v1/companies/${company}/financials.csv`}
            download
          >
            <Download size={16} aria-hidden="true" />
            CSV
          </a>
        }
      >
        Gada pārskati
      </TabTitle>
      <ScrollResults
        flow
        label="Gada pārskatu tabula"
        hasMore={hasMore}
        onLoadMore={loadMore}
      >
        <table className={`${table.table} ${table.stacked} ${table.largeSums}`}>
          <thead>
            <tr>
              <th scope="col">Gads</th>
              {amounts.map(([key, label]) => (
                <th key={key} scope="col" className={table.number}>
                  {label}
                </th>
              ))}
              <th scope="col" className={table.number}>
                Darbinieki
              </th>
            </tr>
          </thead>
          <tbody>
            {shown.map((report) => {
              const period = periodCaption(report, reports);
              return (
                <tr key={report.id}>
                  <th scope="row">
                    {report.year}
                    {period && <small>{period}</small>}
                  </th>
                  {amounts.map(([key, label]) => (
                    <td
                      key={key}
                      className={`${table.number} ${(report[key] ?? 0) < 0 ? table.negative : ""}`}
                      data-label={label}
                    >
                      {money(report[key], report.currency)}
                    </td>
                  ))}
                  <td className={table.number} data-label="Darbinieki">
                    {number(report.employees)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </ScrollResults>
    </>
  );
}
