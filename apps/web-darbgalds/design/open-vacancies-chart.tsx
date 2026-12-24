"use client";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { number } from "@shared/lib/format";
import {
  chartAxis,
  chartGrid,
  ChartPlot,
  ChartTooltip,
} from "@/components/chart";

/** Open vacancies at each month's last import, as bars. */
export function OpenVacanciesChart({
  months,
  label,
}: {
  months: { label: string; open_vacancies: number }[];
  /** The figures in words, for screen readers. */
  label: string;
}) {
  return (
    <ChartPlot short label={label}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={months}
          margin={{ top: 6, right: 8, bottom: 0, left: 0 }}
        >
          <CartesianGrid {...chartGrid} />
          <XAxis dataKey="label" minTickGap={16} {...chartAxis} />
          <YAxis width={32} allowDecimals={false} {...chartAxis} />
          <Tooltip
            isAnimationActive={false}
            cursor={{ fill: "var(--soft)" }}
            content={({ active, payload }) =>
              active && payload?.[0] ? (
                <ChartTooltip
                  title={payload[0].payload.label}
                  value={`${number(Number(payload[0].value))} atvērtas vakances`}
                />
              ) : null
            }
          />
          <Bar
            dataKey="open_vacancies"
            fill="var(--chart-1)"
            maxBarSize={28}
            isAnimationActive={false}
          />
        </BarChart>
      </ResponsiveContainer>
    </ChartPlot>
  );
}
