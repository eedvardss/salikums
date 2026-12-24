import type { ReactNode } from "react";
import { Info } from "lucide-react";
import type { Fact } from "./company-tab-ui";

/** The full statement's class names, styled in app/styles/company-people.css. */
export const classes: Record<string, string> = {
  reports: "centrs-full-report",
  tabs: "statement-tabs",
  panel: "statement-panel",
  groups: "statement-groups",
  group: "statement-group",
  total: "statement-total",
};

/** The report's title and year picker, and the period when it is not a calendar year. */
export function ReportHeader({
  period,
  children,
}: {
  period?: string;
  children: ReactNode;
}) {
  return (
    <>
      <h2>Finanšu pārskats</h2>
      <div className="chart-toolbar">{children}</div>
      {period && <p className="statement-context">{period}</p>}
    </>
  );
}

/** Where the report comes from, on request. */
export function ReportFacts({ facts }: { facts: Fact[] }) {
  return (
    <details className="statement-info">
      <summary>
        <Info size={13} /> Par pārskatu
      </summary>
      <dl>
        {facts
          .filter(([, value]) => value)
          .map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
      </dl>
    </details>
  );
}
