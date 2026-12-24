import { TrendChart } from "@shared/components/company-profile/trend-chart";
import type { Metric } from "@shared/components/company-profile/finance-metrics";
import type { Financial } from "@shared/lib/types";

/** One figure over the years, when any report states it. */
export function Trend({
  reports,
  metric,
  selected,
}: {
  reports: Financial[];
  metric: Metric;
  selected: Financial;
}) {
  if (reports.every((report) => report[metric] == null))
    return <p className="empty-inline">Šim rādītājam nav publicētu datu.</p>;
  return <TrendChart reports={reports} metric={metric} selected={selected} />;
}
