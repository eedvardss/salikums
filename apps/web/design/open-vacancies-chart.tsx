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
    <div style={{ height: 120 }} role="img" aria-label={label}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={months}
          margin={{ top: 6, right: 8, bottom: 0, left: 0 }}
        >
          <CartesianGrid vertical={false} stroke="#ececf0" />
          <XAxis
            dataKey="label"
            tickLine={false}
            axisLine={false}
            minTickGap={16}
            tick={{ fontSize: 12, fill: "#626269" }}
          />
          <YAxis
            width={32}
            allowDecimals={false}
            tickLine={false}
            axisLine={false}
            tick={{ fontSize: 12, fill: "#626269" }}
          />
          <Tooltip
            isAnimationActive={false}
            cursor={{ fill: "#f5f5f7" }}
            formatter={(value) => [value, "Atvērtas vakances"]}
            labelFormatter={(label) => String(label)}
          />
          <Bar
            dataKey="open_vacancies"
            fill="#1d6653"
            maxBarSize={28}
            isAnimationActive={false}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
