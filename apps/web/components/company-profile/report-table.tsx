import { Download } from "lucide-react";
import type { Financial } from "@shared/lib/types";
import { money, number } from "@shared/lib/format";
import { periodCaption } from "@shared/lib/financial";
import ScrollResults from "@shared/components/scroll-results";
import { useShownRows } from "@shared/components/use-shown-rows";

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
      <div className="section-title">
        <h2>Gada pārskati</h2>
        <a
          className="button small"
          href={`/api/v1/companies/${company}/financials.csv`}
          download
        >
          <Download size={14} />
          CSV
        </a>
      </div>
      <ScrollResults
        label="Gada pārskatu tabula"
        hasMore={hasMore}
        onLoadMore={loadMore}
        resetKey={company}
      >
        <table className="annual-table">
          <thead>
            <tr>
              <th>Gads</th>
              <th>Apgrozījums</th>
              <th>Peļņa pēc nodokļiem</th>
              <th>Pārskata gada peļņa</th>
              <th>Aktīvi</th>
              <th>Darbinieki</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((r) => (
              <tr key={r.id}>
                <th scope="row">
                  {r.year}
                  {periodCaption(r, reports) && (
                    <small>{periodCaption(r, reports)}</small>
                  )}
                </th>
                <td>{money(r.turnover, r.currency)}</td>
                <td>{money(r.profit_after_tax, r.currency)}</td>
                <td>{money(r.profit, r.currency)}</td>
                <td>{money(r.assets, r.currency)}</td>
                <td>{number(r.employees)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollResults>
    </>
  );
}
