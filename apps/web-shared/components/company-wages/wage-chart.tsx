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
import { number } from "../../lib/format";
import {
  ChartPlot,
  ChartTooltip,
  chartAxis,
  chartColours,
  chartGrid,
} from "@design/chart";
import {
  wageChangeText,
  wageNetValue,
  wagePeriod,
  wageValue,
  type WageChartPoint,
  type WagePoint,
} from "../../lib/wages";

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
    <ChartPlot
      label={`Vidējā bruto alga, aplēse EUR mēnesī ${kind === "quarter" ? "pa ceturkšņiem" : "pa gadiem"}; tabulas vēsture zem grafika`}
    >
      <ResponsiveContainer width="100%" height="100%">
        <LineChart
          data={points}
          margin={{ top: 10, right: 14, bottom: 0, left: 0 }}
        >
          <CartesianGrid {...chartGrid} />
          <XAxis dataKey="label" {...chartAxis} minTickGap={24} />
          <YAxis
            width={52}
            {...chartAxis}
            tickFormatter={(value: number) => number(value)}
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
            stroke={chartColours.line}
            strokeWidth={2}
            connectNulls={false}
            isAnimationActive={false}
            dot={{
              r: 2.5,
              fill: chartColours.line,
              stroke: chartColours.background,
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
                fill={chartColours.line}
                stroke={chartColours.background}
                strokeWidth={2}
              />
            )}
        </LineChart>
      </ResponsiveContainer>
    </ChartPlot>
  );
}

function WageTooltip({ point }: { point: WagePoint }) {
  const change = wageChangeText(point);
  return (
    <ChartTooltip
      title={`${wagePeriod(point.period)} · VID`}
      value={wageValue(point)}
      notes={[
        ...(point.estimated_monthly_net_eur != null
          ? [`neto, aptuveni ${wageNetValue(point)}`]
          : []),
        ...(change && point.change_from
          ? [`${change} pret ${wagePeriod(point.change_from)}`]
          : []),
      ]}
    />
  );
}
