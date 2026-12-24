"use client";
import { useMemo, useState } from "react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  ReferenceLine,
} from "recharts";
import type { Profile } from "@shared/lib/types";
import {
  comparisonTimeline,
  comparisonChartValue,
  type ComparisonMetric,
} from "@shared/lib/comparison";
import { compactNumber, date, money, number } from "@shared/lib/format";
import Select from "@shared/components/select";
import { companyInsightName } from "@shared/lib/financial-insights";
import { coversCalendarYear } from "@shared/lib/financial";

const series = [
  { key: "left", color: "#1d6653" },
  { key: "right", color: "#477db8" },
] as const;
const metrics: { key: ComparisonMetric; title: string }[] = [
  { key: "turnover", title: "Apgrozījums" },
  { key: "profit_after_tax", title: "Peļņa pēc nodokļiem" },
  { key: "assets", title: "Aktīvi" },
  { key: "employees", title: "Darbinieki" },
];
const compact = (n: number) => compactNumber(n, [1, 1, 0]);

type ChartPoint = ReturnType<typeof comparisonTimeline>[number] & {
  leftValue: number | null;
  rightValue: number | null;
};

/** Both companies' figures for the year under the pointer. */
function ComparisonTooltip({
  point,
  metric,
  currency,
  names,
}: {
  point: ChartPoint;
  metric: ComparisonMetric;
  currency: string;
  names: { left: string; right: string };
}) {
  // Dates matter only when a report does not cover its calendar year.
  const showPeriods = [point.left, point.right].some(
    (r) => r && !coversCalendarYear(r),
  );
  return (
    <div className="financial-tooltip comparison-tooltip">
      <span className="financial-tooltip-year">{point.year}</span>
      {series.map((s) => (
        <div className="comparison-tooltip-row" key={s.key}>
          <span>
            <i style={{ backgroundColor: s.color }} />
            {names[s.key]}
          </span>
          <strong>
            {metric === "employees"
              ? number(point[`${s.key}Value`])
              : money(point[`${s.key}Value`], currency)}
          </strong>
          {showPeriods && point[s.key] && (
            <small>
              {date(point[s.key]?.period_start)}–
              {date(point[s.key]?.period_end)}
            </small>
          )}
        </div>
      ))}
    </div>
  );
}

export default function ComparisonCharts({
  left,
  right,
  kind,
  currency,
  selectedYear,
}: {
  left: Profile;
  right: Profile;
  kind: string;
  currency: string;
  selectedYear?: number;
}) {
  const [metricKey, setMetric] = useState<ComparisonMetric>("turnover");
  const metric = metrics.find((m) => m.key === metricKey)!;
  const points = useMemo(
    () =>
      comparisonTimeline(
        left.financials.filter((r) => r.currency === currency),
        right.financials.filter((r) => r.currency === currency),
        kind,
      ).map((p) => ({
        ...p,
        leftValue: comparisonChartValue(p.left, metricKey, currency),
        rightValue: comparisonChartValue(p.right, metricKey, currency),
      })),
    [left.financials, right.financials, kind, currency, metricKey],
  );
  const hasData = points.some(
    (p) => p.leftValue !== null || p.rightValue !== null,
  );
  const names = {
    left: companyInsightName(left.company),
    right: companyInsightName(right.company),
  };
  return (
    <div className="comparison-charts">
      <div className="comparison-chart-key">
        <div className="comparison-legend" aria-label="Uzņēmumu apzīmējumi">
          {series.map((s) => (
            <span key={s.key}>
              <i
                style={{
                  borderColor: s.color,
                  borderTopStyle: "solid",
                }}
              />
              {names[s.key]}
            </span>
          ))}
        </div>
        <Select
          label="Grafika rādītājs"
          value={metricKey}
          options={metrics.map((m) => ({ value: m.key, label: m.title }))}
          onValueChange={(value) => setMetric(value as ComparisonMetric)}
        />
      </div>
      <div className="charts-grid">
        <section
          className="chart-block"
          key={metric.key}
          aria-label={`${metric.title} pa gadiem`}
        >
          <h3 className="sr-only">{metric.title}</h3>
          {hasData ? (
            <div className="chart">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart
                  data={points}
                  margin={{ top: 12, right: 12, bottom: 0, left: 0 }}
                  accessibilityLayer
                >
                  <CartesianGrid vertical={false} stroke="#e8ece8" />
                  <XAxis
                    dataKey="year"
                    axisLine={false}
                    tickLine={false}
                    tick={{ fontSize: 11, fill: "#798078" }}
                    minTickGap={26}
                  />
                  <YAxis
                    tickFormatter={
                      metric.key === "employees"
                        ? (value: number) => number(value)
                        : compact
                    }
                    axisLine={false}
                    tickLine={false}
                    tick={{ fontSize: 11, fill: "#798078" }}
                    width={65}
                    allowDecimals={metric.key !== "employees"}
                  />
                  {metric.key === "profit_after_tax" && (
                    <ReferenceLine y={0} stroke="#bfcac3" />
                  )}
                  {selectedYear !== undefined && (
                    <ReferenceLine
                      x={selectedYear}
                      stroke="#bfcac3"
                      strokeDasharray="2 4"
                    />
                  )}
                  <Tooltip
                    cursor={false}
                    isAnimationActive={false}
                    filterNull={false}
                    content={({ active, label }) => {
                      const point = points.find(
                        (p) => p.year === Number(label),
                      );
                      return active && point ? (
                        <ComparisonTooltip
                          point={point}
                          metric={metricKey}
                          currency={currency}
                          names={names}
                        />
                      ) : null;
                    }}
                  />
                  {series.map((s) => (
                    <Line
                      key={s.key}
                      dataKey={`${s.key}Value`}
                      name={names[s.key]}
                      type="linear"
                      stroke={s.color}
                      strokeWidth={2}
                      dot={{ r: 2, strokeWidth: 0, fill: s.color }}
                      activeDot={{ r: 4, stroke: "#fff", strokeWidth: 2 }}
                      connectNulls={false}
                      isAnimationActive={false}
                    />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <p className="empty-inline">
              Šim rādītājam nav datu
              {metric.key !== "employees" && currency !== "UNKNOWN"
                ? ` ${currency}`
                : ""}
              .
            </p>
          )}
        </section>
      </div>
    </div>
  );
}
