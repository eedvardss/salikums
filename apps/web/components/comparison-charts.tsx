"use client";
import { useState } from "react";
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
import type { Profile } from "@/lib/types";
import {
  comparisonTimeline,
  comparisonChartValue,
  type ComparisonMetric,
} from "@/lib/comparison";
import { date, money, number } from "@/lib/format";
import Select from "./select";
import { companyInsightName } from "@/lib/financial-insights";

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
const compact = (n: number) =>
  Math.abs(n) >= 1e6
    ? `${number(n / 1e6, 1)} milj.`
    : Math.abs(n) >= 1e3
      ? `${number(n / 1e3, 1)} tūkst.`
      : number(n);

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
  const timeline = comparisonTimeline(
    left.financials.filter((r) => r.currency === currency),
    right.financials.filter((r) => r.currency === currency),
    kind,
  );
  const [metricKey, setMetric] = useState<ComparisonMetric>("turnover");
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
        {metrics
          .filter((m) => m.key === metricKey)
          .map((metric) => {
            const points = timeline.map((p) => ({
              ...p,
              leftValue: comparisonChartValue(p.left, metric.key, currency),
              rightValue: comparisonChartValue(p.right, metric.key, currency),
            }));
            const hasData = points.some(
              (p) => p.leftValue !== null || p.rightValue !== null,
            );
            return (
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
                            if (!active || !point) return null;
                            const a = point.left,
                              b = point.right;
                            const showPeriods = !!(
                              (a &&
                                (!a.period_start ||
                                  !a.period_end ||
                                  a.period_start !== `${point.year}-01-01` ||
                                  a.period_end !== `${point.year}-12-31`)) ||
                              (b &&
                                (!b.period_start ||
                                  !b.period_end ||
                                  b.period_start !== `${point.year}-01-01` ||
                                  b.period_end !== `${point.year}-12-31`))
                            );
                            return (
                              <div className="financial-tooltip comparison-tooltip">
                                <span className="financial-tooltip-year">
                                  {point.year}
                                </span>
                                {series.map((s) => (
                                  <div
                                    className="comparison-tooltip-row"
                                    key={s.key}
                                  >
                                    <span>
                                      <i style={{ backgroundColor: s.color }} />
                                      {names[s.key]}
                                    </span>
                                    <strong>
                                      {metric.key === "employees"
                                        ? number(point[`${s.key}Value`])
                                        : money(
                                            point[`${s.key}Value`],
                                            currency,
                                          )}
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
            );
          })}
      </div>
    </div>
  );
}
