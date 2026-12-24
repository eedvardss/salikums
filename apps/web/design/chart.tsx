import type { ReactNode } from "react";

/** Axis and grid of the finance charts; Recharts takes them as props. */
export const chartAxis = {
  tickLine: false,
  axisLine: false,
  tick: { fontSize: 11, fill: "#78817c" },
} as const;
export const chartGrid = { vertical: false, stroke: "#e9eeeb" } as const;
export const chartColours = {
  line: "#1d6653",
  negative: "#b65750",
  zero: "#d7dfda",
  background: "white",
};
/** How a figure's trend is filled, and the size of the chosen year's dot and the others. */
export const trendLook = { fill: 0.035, chosenDot: 4, dot: 2.4 };

/** The drawing's box, described in words for screen readers. */
export function ChartPlot({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <div className="centrs-plot" role="img" aria-label={label}>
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
    <div className="financial-tooltip">
      <span>{title}</span>
      <strong>{value}</strong>
      {notes.map((note, index) => (
        <span key={index}>{note}</span>
      ))}
    </div>
  );
}
