"use client";
import { useMemo } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { Profile } from "@shared/lib/types";
import {
  comparisonChartValue,
  comparisonTimeline,
} from "@shared/lib/comparison";
import { compactNumber, date, number } from "@shared/lib/format";
import { coversCalendarYear } from "@shared/lib/financial";
import { chartAxis, chartGrid, ChartPlot, ChartTooltip } from "@design/chart";
import PaneHeader from "../workbench/pane-header";
import { PaneBody, PaneNote } from "../workbench/pane-parts";
import CompanyMark, { companyColors } from "./company-mark";
import { measures, measureText, type MeasureKey } from "./measures";
import styles from "./comparison-chart.module.css";

const sides = [
  { side: 0, report: "left", value: "leftValue" },
  { side: 1, report: "right", value: "rightValue" },
] as const;

type ChartPoint = ReturnType<typeof comparisonTimeline>[number] & {
  leftValue: number | null;
  rightValue: number | null;
};

/** Both companies' figures for the year under the pointer. */
function YearTooltip({
  point,
  names,
  text,
}: {
  point: ChartPoint;
  names: [string, string];
  text: (value: number | null) => string;
}) {
  // Dates matter only when a report does not cover its calendar year.
  const unusual = sides
    .map(({ report }) => point[report])
    .filter((report) => report && !coversCalendarYear(report));
  return (
    <ChartTooltip
      title={point.year}
      value={sides.map(({ side, value }) => (
        <span className={styles.pointed} key={side}>
          <CompanyMark side={side} /> {names[side]}
          <b>{text(point[value])}</b>
        </span>
      ))}
      notes={unusual.map(
        (report) => `${date(report?.period_start)}–${date(report?.period_end)}`,
      )}
    />
  );
}

/** One measure of both companies over the years. */
export function ComparisonChart({
  left,
  right,
  names,
  kind,
  currency,
  selectedYear,
  measureKey,
}: {
  left: Profile;
  right: Profile;
  names: [string, string];
  kind: string;
  currency: string;
  selectedYear?: number;
  measureKey: MeasureKey;
}) {
  const { label } = measures.find(({ key }) => key === measureKey)!;
  const counted = measureKey === "employees";
  const points = useMemo(
    () =>
      comparisonTimeline(
        left.financials.filter((r) => r.currency === currency),
        right.financials.filter((r) => r.currency === currency),
        kind,
      ).map((p) => ({
        ...p,
        leftValue: comparisonChartValue(p.left, measureKey, currency),
        rightValue: comparisonChartValue(p.right, measureKey, currency),
      })),
    [left.financials, right.financials, kind, currency, measureKey],
  );
  const hasData = points.some(
    (p) => p.leftValue !== null || p.rightValue !== null,
  );
  const unit = counted || currency === "UNKNOWN" ? "" : currency;
  return (
    <section>
      <PaneHeader level={2} title={label} meta={unit}>
        <span className={styles.legend}>
          {sides.map(({ side }) => (
            <span key={side}>
              <CompanyMark side={side} /> {names[side]}
            </span>
          ))}
        </span>
      </PaneHeader>
      {!hasData ? (
        <PaneNote>Šim rādītājam nav datu{unit && ` ${unit}`}.</PaneNote>
      ) : (
        <PaneBody>
          <ChartPlot label={`${label} pa gadiem: ${names.join(" un ")}`}>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={points}
                margin={{ top: 12, right: 12, bottom: 0, left: 0 }}
              >
                <CartesianGrid {...chartGrid} />
                <XAxis dataKey="year" {...chartAxis} minTickGap={26} />
                <YAxis
                  {...chartAxis}
                  width={65}
                  allowDecimals={!counted}
                  tickFormatter={(value: number) =>
                    counted ? number(value) : compactNumber(value, [1, 1, 0])
                  }
                />
                <ReferenceLine y={0} stroke="var(--chart-4)" />
                {selectedYear !== undefined && (
                  <ReferenceLine
                    x={selectedYear}
                    stroke="var(--chart-4)"
                    strokeDasharray="2 4"
                  />
                )}
                <Tooltip
                  cursor={false}
                  isAnimationActive={false}
                  filterNull={false}
                  content={({ active, label: year }) => {
                    const point = points.find((p) => p.year === Number(year));
                    return active && point ? (
                      <YearTooltip
                        point={point}
                        names={names}
                        text={(value) =>
                          measureText(measureKey, value, currency)
                        }
                      />
                    ) : null;
                  }}
                />
                {sides.map(({ side, value }) => (
                  <Line
                    key={side}
                    dataKey={value}
                    name={names[side]}
                    type="linear"
                    stroke={companyColors[side]}
                    strokeWidth={2}
                    dot={{ r: 2.5, strokeWidth: 0, fill: companyColors[side] }}
                    activeDot={{ r: 5, stroke: "var(--paper)", strokeWidth: 2 }}
                    connectNulls={false}
                    isAnimationActive={false}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </ChartPlot>
        </PaneBody>
      )}
    </section>
  );
}
