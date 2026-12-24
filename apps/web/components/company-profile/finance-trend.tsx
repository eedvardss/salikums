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
import type { Financial } from "@shared/lib/types";
import { compactNumber, date, money, number } from "@shared/lib/format";
import { periodCaption } from "@shared/lib/financial";
import {
  metricLabel,
  type Metric,
} from "@shared/components/company-profile/finance-metrics";

const compact = (n: number) => compactNumber(n, [1, 0, 0]);

/** One figure over the years as an area chart; the selected report's dot is larger. */
export function Trend({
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
    <div className="centrs-chart">
      <div className="centrs-chart-caption">
        <span>{metricLabel(metric)}</span>
        <span>
          {metric === "employees" ? "Darbinieki" : selected.currency} ·{" "}
          {points[0]?.year}–{points.at(-1)?.year}
        </span>
      </div>
      {points.some((r) => r[metric] != null) ? (
        <div
          className="centrs-plot"
          role="img"
          aria-label={`${metricLabel(metric)} pa gadiem`}
        >
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart
              data={points}
              margin={{ top: 12, right: 16, bottom: 0, left: 0 }}
            >
              <CartesianGrid vertical={false} stroke="#e9eeeb" />
              <XAxis
                dataKey="label"
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 11, fill: "#78817c" }}
                minTickGap={32}
              />
              <YAxis
                width={66}
                tickLine={false}
                axisLine={false}
                tickFormatter={compact}
                tick={{ fontSize: 11, fill: "#78817c" }}
                domain={[(v) => Math.min(0, v), "auto"]}
              />
              <ReferenceLine y={0} stroke="#d7dfda" />
              <Tooltip
                isAnimationActive={false}
                content={({ active, payload }) => {
                  const p = payload?.[0]?.payload as Financial | undefined;
                  return active && p ? (
                    <div className="financial-tooltip">
                      <span>
                        {date(p.period_start)}–{date(p.period_end)}
                      </span>
                      <strong>
                        {metric === "employees"
                          ? number(p[metric])
                          : money(p[metric], p.currency)}
                      </strong>
                    </div>
                  ) : null;
                }}
              />
              <Area
                dataKey={metric}
                type="linear"
                stroke="#1d6653"
                strokeWidth={2}
                fill="#1d6653"
                fillOpacity={0.035}
                connectNulls={false}
                isAnimationActive={false}
                dot={({ cx, cy, payload }) => (
                  <circle
                    key={payload.id}
                    cx={cx}
                    cy={cy}
                    r={payload.id === selected.id ? 4 : 2.4}
                    fill={
                      metric === "profit_after_tax" && payload[metric] < 0
                        ? "#b65750"
                        : "#1d6653"
                    }
                    stroke="white"
                    strokeWidth={1}
                  />
                )}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <p className="empty-inline">Šim rādītājam nav publicētu datu.</p>
      )}
    </div>
  );
}
