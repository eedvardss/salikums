import {
  AreaChart,
  Area,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
} from "recharts";
import type { Financial } from "../../lib/types";
import { compactNumber, date, money, number } from "../../lib/format";
import { periodCaption } from "../../lib/financial";
import {
  ChartPlot,
  ChartTooltip,
  chartAxis,
  chartColours,
  chartGrid,
  trendLook,
} from "@design/chart";
import { metricLabel, type Metric } from "./finance-metrics";

const compact = (n: number) => compactNumber(n, [1, 0, 0]);

/** One figure over the years as an area chart; the selected report's dot is larger. */
export function TrendChart({
  reports,
  metric,
  selected,
}: {
  reports: Financial[];
  metric: Metric;
  selected: Financial;
}) {
  const points = [...reports].reverse().map((r) => ({
    ...r,
    label: periodCaption(r, reports)
      ? `${r.year} · ${date(r.period_end)}`
      : String(r.year),
  }));
  return (
    <ChartPlot
      label={`${metricLabel(metric)} pa gadiem, ${points[0]?.year}–${points.at(-1)?.year}`}
    >
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart
          data={points}
          margin={{ top: 12, right: 16, bottom: 0, left: 0 }}
        >
          <CartesianGrid {...chartGrid} />
          <XAxis dataKey="label" {...chartAxis} minTickGap={32} />
          <YAxis
            width={66}
            {...chartAxis}
            tickFormatter={compact}
            domain={[(v) => Math.min(0, v), "auto"]}
          />
          <ReferenceLine y={0} stroke={chartColours.zero} />
          <Tooltip
            isAnimationActive={false}
            content={({ active, payload }) => {
              const report = payload?.[0]?.payload as Financial | undefined;
              return active && report ? (
                <ChartTooltip
                  title={`${date(report.period_start)}–${date(report.period_end)}`}
                  value={
                    metric === "employees"
                      ? number(report[metric])
                      : money(report[metric], report.currency)
                  }
                />
              ) : null;
            }}
          />
          <Area
            dataKey={metric}
            type="linear"
            stroke={chartColours.line}
            strokeWidth={2}
            fill={chartColours.line}
            fillOpacity={trendLook.fill}
            connectNulls={false}
            isAnimationActive={false}
            dot={({ cx, cy, payload }) => (
              <circle
                key={payload.id}
                cx={cx}
                cy={cy}
                r={
                  payload.id === selected.id
                    ? trendLook.chosenDot
                    : trendLook.dot
                }
                fill={
                  payload[metric] < 0
                    ? chartColours.negative
                    : chartColours.line
                }
                stroke={chartColours.background}
                strokeWidth={1}
              />
            )}
          />
        </AreaChart>
      </ResponsiveContainer>
    </ChartPlot>
  );
}
