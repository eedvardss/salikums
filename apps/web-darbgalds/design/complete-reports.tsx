import type { ReactNode } from "react";
import Facts, { type Fact } from "@/components/facts";
import PaneHeader from "@/components/workbench/pane-header";
import { AboutData } from "@shared/components/company-tab-ui";
import styles from "./complete-reports.module.css";

export { styles as classes };

/** The report's title bar with its year picker, and the period when it is not a calendar year. */
export function ReportHeader({
  period,
  children,
}: {
  period?: string;
  children: ReactNode;
}) {
  return (
    <div className={styles.title}>
      <PaneHeader title="Finanšu pārskats" meta={period}>
        {children}
      </PaneHeader>
    </div>
  );
}

/** Where the report comes from, on request. */
export function ReportFacts({ facts }: { facts: Fact[] }) {
  return (
    <AboutData>
      <Facts facts={facts} />
    </AboutData>
  );
}
