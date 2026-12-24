import type { ReactNode } from "react";
import styles from "./chart.module.css";

/** Axis and grid of every line, area and bar chart; Recharts takes them as props. */
export const chartAxis = {
  tickLine: false,
  axisLine: false,
  tick: { fontSize: 12, fill: "var(--chart-label)" },
} as const;
export const chartGrid = {
  vertical: false,
  stroke: "var(--chart-grid)",
} as const;

export const chartColours = {
  line: "var(--chart-1)",
  negative: "var(--red)",
  zero: "var(--line-strong)",
  background: "var(--paper)",
};
/** How a figure's trend is filled, and the size of the chosen year's dot and the others. */
export const trendLook = { fill: 0.05, chosenDot: 5, dot: 3 };

/** The drawing's box, described in words for screen readers. */
export function ChartPlot({
  label,
  short = false,
  children,
}: {
  label: string;
  short?: boolean;
  children: ReactNode;
}) {
  return (
    <div
      className={styles.plot}
      data-short={short || undefined}
      role="img"
      aria-label={label}
    >
      {children}
    </div>
  );
}

/** What a chart shows at the pointer: when, how much and any remark. */
export function ChartTooltip({
  title,
  value,
  notes = [],
}: {
  title: ReactNode;
  value: ReactNode;
  notes?: ReactNode[];
}) {
  return (
    <div className={styles.tooltip}>
      <span>{title}</span>
      <strong>{value}</strong>
      {notes.map((note, index) => (
        <span key={index}>{note}</span>
      ))}
    </div>
  );
}
