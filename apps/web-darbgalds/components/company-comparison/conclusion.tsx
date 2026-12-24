import type { Financial, Profile } from "@shared/lib/types";
import { pairConclusion } from "@shared/lib/company-pair";
import {
  companyInsightName,
  INSIGHT_VERSION,
} from "@shared/lib/financial-insights";
import { Evidence } from "@shared/components/company-comparison/evidence";
import { PaneBody } from "../workbench/pane-parts";
import PairTable, { type PairRow } from "./pair-table";
import styles from "./conclusion.module.css";

/** What the two reports say together, with the working behind it. */
export function Conclusion({
  left,
  right,
  leftReport,
  rightReport,
}: {
  left: Profile;
  right: Profile;
  leftReport?: Financial;
  rightReport?: Financial;
}) {
  const result = pairConclusion(left, right, leftReport, rightReport);
  if (!result) return null;
  const { insights, conclusion, evidence, figure } = result;
  return (
    <section aria-label="Kopsavilkums" data-rule-version={INSIGHT_VERSION}>
      <PaneBody>
        <div className={styles.text}>
          {conclusion ? (
            <>
              <h2>{conclusion.title}</h2>
              <p>{conclusion.explanation}</p>
            </>
          ) : (
            insights.map((insight) => <p key={insight.id}>{insight.text}</p>)
          )}
          <Evidence
            key={evidence.map(({ id }) => id).join()}
            label={conclusion ? "Pamatojums un avoti" : "Aprēķini un avoti"}
            insights={evidence}
          />
        </div>
      </PaneBody>
      {conclusion && (
        <PairTable
          figures
          caption="Secinājuma rādītāji"
          names={[
            companyInsightName(left.company),
            companyInsightName(right.company),
          ]}
          rows={conclusion.measures.map(({ label, unit, values }) => ({
            label,
            values: values.map((value) =>
              figure(value, unit),
            ) as PairRow["values"],
          }))}
        />
      )}
    </section>
  );
}
