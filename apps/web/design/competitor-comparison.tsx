import type { ReactNode } from "react";
import layout from "./competitor-comparison.module.css";

export { ViewSwitch } from "./view-switch";

/** The table's own styles are in app/styles/centrs/competitors.css. */
export const classes: Record<string, string> = {
  ...layout,
  comparison: "competitor-comparison",
  filters: "centrs-controls",
  scroll: "competitor-results-scroll",
  content: "competitor-result-content",
  footer: "competitor-footer",
  table: "competitor-table",
  rank: "competitor-rank",
  company: "competitor-company",
  sort: "competitor-sort",
  gap: "competitor-gap",
  compare: "competitor-compare",
};

/** The ranking in a box that scrolls sideways; keeps its height while the first rows load. */
export function TableFrame({
  waiting,
  children,
}: {
  waiting: boolean;
  children: ReactNode;
}) {
  return (
    <>
      <span className="competitor-scroll-hint" aria-hidden="true">
        Ritini horizontāli ↔
      </span>
      <div className="competitor-table-scroll">{children}</div>
      {waiting && <div className="competitor-loading" aria-hidden="true" />}
    </>
  );
}

/** The words of a link that leaves the profile, with an arrow. */
export function LinkText({ children }: { children: string }) {
  return <>{children} ↗</>;
}
