import { TrendChart } from "@shared/components/company-profile/trend-chart";
import {
  metricLabel,
  type Metric,
} from "@shared/components/company-profile/finance-metrics";
import type { Financial } from "@shared/lib/types";

/** One figure over the years under its name, unit and period. */
export function Trend({
  reports,
  metric,
  selected,
}: {
  /** Newest first. */
  reports: Financial[];
  metric: Metric;
  selected: Financial;
}) {
  return (
    <div className="centrs-chart">
      <div className="centrs-chart-caption">
        <span>{metricLabel(metric)}</span>
        <span>
          {metric === "employees" ? "Darbinieki" : selected.currency} ·{" "}
          {reports.at(-1)?.year}–{reports[0]?.year}
        </span>
      </div>
      {reports.some((report) => report[metric] != null) ? (
        <TrendChart reports={reports} metric={metric} selected={selected} />
      ) : (
        <p className="empty-inline">Šim rādītājam nav publicētu datu.</p>
      )}
    </div>
  );
}
