"use client";
import { useState } from "react";
import {
  ResponsiveContainer,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  AreaChart,
  Area,
  BarChart,
  Bar,
  Cell,
  type TooltipContentProps,
} from "recharts";
import Select from "./select";
import type { Financial } from "@/lib/types";
import { number, money, date } from "@/lib/format";
import { periodCaption } from "@/lib/financial";
const shortNumber = (n: number) =>
  Math.abs(n) >= 1000000
    ? `${number(n / 1000000, 1)} milj.`
    : Math.abs(n) >= 1000
      ? `${number(n / 1000, 0)} tūkst.`
      : number(n);
function ChartTooltip({
  active,
  payload,
  label,
  currency,
  employee = false,
  profit = false,
}: Pick<TooltipContentProps<number, string>, "active" | "payload" | "label"> & {
  currency: string;
  employee?: boolean;
  profit?: boolean;
}) {
  const value = payload?.[0]?.value;
  if (!active || typeof value !== "number") return null;
  return (
    <div className="financial-tooltip">
      <span className="financial-tooltip-year">
        {label ?? payload[0]?.payload?.chartLabel}
      </span>
      <strong
        className={
          profit ? (value < 0 ? "negative" : value > 0 ? "positive" : "") : ""
        }
      >
        {employee ? number(value) : money(value, currency)}
      </strong>
    </div>
  );
}
export default function FinancialCharts({ reports }: { reports: Financial[] }) {
  const currencies = Array.from(new Set(reports.map((r) => r.currency)));
  const [selectedCurrency, setCurrency] = useState(currencies[0] || "EUR");
  const currency = currencies.includes(selectedCurrency)
    ? selectedCurrency
    : currencies[0];
  const points = reports
    .filter((r) => r.currency === currency)
    .slice()
    .reverse()
    .map((r) => ({
      ...r,
      chartLabel: periodCaption(r, reports)
        ? `${r.year} · ${date(r.period_end)}`
        : String(r.year),
      periodLabel: `${date(r.period_start)}–${date(r.period_end)}`,
    }));
  return (
    <>
      {currencies.length > 1 && (
        <div className="chart-toolbar">
          <Select
            label="Valūta"
            value={currency}
            onValueChange={setCurrency}
            options={currencies.map((c) => ({ value: c, label: c }))}
          />
        </div>
      )}
      <div className="charts-grid">
        {(
          [
            { key: "turnover", title: "Apgrozījums", color: "#1d6653" },
            {
              key: "profit_after_tax",
              title: "Peļņa pēc nodokļiem",
              color: "#527c70",
            },
            { key: "assets", title: "Aktīvi", color: "#667e94" },
            { key: "employees", title: "Darbinieku skaits", color: "#9a8362" },
          ] as const
        ).map((metric) => (
          <div className="chart-block" key={metric.key}>
            <div className="chart-heading">
              <h3>{metric.title}</h3>
              {metric.key !== "employees" && currencies.length === 1 && (
                <span>{currency}</span>
              )}
            </div>
            {points.some((p) => p[metric.key] != null) ? (
              <>
                <div
                  className="chart"
                  role="img"
                  aria-label={`${metric.title} pa gadiem. Precīzas vērtības pieejamas gada pārskatu tabulā.`}
                >
                  <ResponsiveContainer width="100%" height="100%">
                    {metric.key === "profit_after_tax" ||
                    metric.key === "employees" ? (
                      <BarChart
                        data={points}
                        margin={{ top: 12, right: 8, bottom: 0, left: 0 }}
                      >
                        <CartesianGrid vertical={false} stroke="#e8ece8" />
                        <XAxis
                          dataKey="chartLabel"
                          axisLine={false}
                          tickLine={false}
                          tick={{ fontSize: 12, fill: "#798078" }}
                          minTickGap={24}
                        />
                        <YAxis
                          tickFormatter={shortNumber}
                          axisLine={false}
                          tickLine={false}
                          tick={{ fontSize: 12, fill: "#798078" }}
                          width={62}
                        />
                        <Tooltip
                          cursor={false}
                          shared={false}
                          isAnimationActive={false}
                          offset={10}
                          content={(props) => (
                            <ChartTooltip
                              {...props}
                              currency={currency}
                              employee={metric.key === "employees"}
                              profit={metric.key === "profit_after_tax"}
                            />
                          )}
                        />
                        <Bar
                          dataKey={metric.key}
                          fill={metric.color}
                          radius={[3, 3, 0, 0]}
                          maxBarSize={34}
                          activeBar={{ style: { filter: "brightness(0.82)" } }}
                          isAnimationActive={false}
                        >
                          {points.map((point) => (
                            <Cell
                              key={point.id}
                              fill={
                                metric.key === "profit_after_tax" &&
                                point.profit_after_tax != null &&
                                point.profit_after_tax < 0
                                  ? "var(--red)"
                                  : metric.color
                              }
                            />
                          ))}
                        </Bar>
                      </BarChart>
                    ) : (
                      <AreaChart
                        data={points}
                        margin={{ top: 12, right: 8, bottom: 0, left: 0 }}
                      >
                        <CartesianGrid vertical={false} stroke="#e8ece8" />
                        <XAxis
                          dataKey="chartLabel"
                          axisLine={false}
                          tickLine={false}
                          tick={{ fontSize: 12, fill: "#798078" }}
                          minTickGap={24}
                        />
                        <YAxis
                          tickFormatter={shortNumber}
                          axisLine={false}
                          tickLine={false}
                          tick={{ fontSize: 12, fill: "#798078" }}
                          width={62}
                        />
                        <Tooltip
                          cursor={false}
                          isAnimationActive={false}
                          offset={10}
                          content={(props) => (
                            <ChartTooltip {...props} currency={currency} />
                          )}
                        />
                        <Area
                          dataKey={metric.key}
                          stroke={metric.color}
                          strokeWidth={2}
                          fill={metric.color}
                          fillOpacity={0.055}
                          connectNulls={false}
                          isAnimationActive={false}
                        />
                      </AreaChart>
                    )}
                  </ResponsiveContainer>
                </div>
              </>
            ) : (
              <p className="empty-inline">Šim rādītājam nav publicētu datu.</p>
            )}
          </div>
        ))}
      </div>
    </>
  );
}
