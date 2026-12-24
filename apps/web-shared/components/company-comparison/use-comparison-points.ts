import { useMemo } from "react";
import type { Profile } from "../../lib/types";
import {
  comparisonChartValue,
  comparisonTimeline,
  type ComparisonMetric,
} from "../../lib/comparison";

export type ComparisonPoint = ReturnType<typeof comparisonTimeline>[number] & {
  leftValue: number | null;
  rightValue: number | null;
};

/** One figure of both companies by year; empty when neither ever states it. */
export function useComparisonPoints({
  left,
  right,
  kind,
  currency,
  metric,
}: {
  left: Profile;
  right: Profile;
  kind: string;
  currency: string;
  metric: ComparisonMetric;
}): ComparisonPoint[] {
  return useMemo(() => {
    const points = comparisonTimeline(
      left.financials.filter((report) => report.currency === currency),
      right.financials.filter((report) => report.currency === currency),
      kind,
    ).map((point) => ({
      ...point,
      leftValue: comparisonChartValue(point.left, metric, currency),
      rightValue: comparisonChartValue(point.right, metric, currency),
    }));
    return points.some(
      ({ leftValue, rightValue }) => leftValue !== null || rightValue !== null,
    )
      ? points
      : [];
  }, [left.financials, right.financials, kind, currency, metric]);
}
