import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceDot,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { number } from "@shared/lib/format";
import {
  wageChangeText,
  wageNetValue,
  wagePeriod,
  wageValue,
  type WageChartPoint,
  type WagePoint,
} from "@shared/lib/wages";

const axisTick = { fontSize: 11, fill: "#78817c" };

/** The gross estimate over time; the period of the chosen report year is marked. */
export function WageChart({
  points,
  kind,
  marked,
}: {
  points: WageChartPoint[];
  kind: WagePoint["period_kind"];
  marked: WagePoint | null;
}) {
  return (
    <div
      className="centrs-plot"
      role="img"
      aria-label={`Vidējā bruto alga, aplēse EUR mēnesī ${kind === "quarter" ? "pa ceturkšņiem" : "pa gadiem"}; tabulas vēsture zem grafika`}
    >
      <ResponsiveContainer width="100%" height="100%">
        <LineChart
          data={points}
          margin={{ top: 10, right: 14, bottom: 0, left: 0 }}
        >
          <CartesianGrid vertical={false} stroke="#e9eeeb" />
          <XAxis
            dataKey="label"
            tickLine={false}
            axisLine={false}
            minTickGap={24}
            tick={axisTick}
          />
          <YAxis
            width={52}
            tickLine={false}
            axisLine={false}
            tickFormatter={(value: number) => number(value)}
            tick={axisTick}
            domain={[0, "auto"]}
          />
          <Tooltip
            isAnimationActive={false}
            content={({ active, payload }) => {
              const value = payload?.[0]?.payload as WageChartPoint | undefined;
              return active && value?.point ? (
                <WageTooltip point={value.point} />
              ) : null;
            }}
          />
          <Line
            dataKey="value"
            type="linear"
            stroke="#1d6653"
            strokeWidth={2}
            connectNulls={false}
            isAnimationActive={false}
            dot={{
              r: 2.5,
              fill: "#1d6653",
              stroke: "white",
              strokeWidth: 1,
            }}
            activeDot={{ r: 4 }}
          />
          {marked?.status === "estimated" &&
            marked.estimated_monthly_gross_eur != null && (
              <ReferenceDot
                x={
                  points.find((point) => point.period === marked.period)?.label
                }
                y={marked.estimated_monthly_gross_eur}
                r={5}
                fill="#1d6653"
                stroke="white"
                strokeWidth={2}
              />
            )}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

function WageTooltip({ point }: { point: WagePoint }) {
  const change = wageChangeText(point);
  return (
    <div className="financial-tooltip company-wage-tooltip">
      <span>{wagePeriod(point.period)} · VID</span>
      <strong>{wageValue(point)}</strong>
      {point.estimated_monthly_net_eur != null && (
        <span>neto, aptuveni {wageNetValue(point)}</span>
      )}
      {change && point.change_from && (
        <span>
          {change} pret {wagePeriod(point.change_from)}
        </span>
      )}
    </div>
  );
}
