import {
  comparisonConclusion,
  financialInsights,
  INSIGHT_VERSION,
  type Insight,
  type InsightSubject,
} from "@shared/lib/financial-insights";
import { date, money, number, reportLabel } from "@shared/lib/format";
import { PaneBody } from "../workbench/pane-parts";
import PairTable, { type PairRow } from "./pair-table";
import styles from "./conclusion.module.css";

const sourceUrl = "https://data.gov.lv/dati/dataset/gada-parskatu-finansu-dati";

/** What the two reports say together, with the working behind it. */
export function Conclusion({
  left,
  right,
}: {
  left: InsightSubject;
  right: InsightSubject;
}) {
  const insights = financialInsights(left, right);
  const conclusion = comparisonConclusion(left, right);
  if (!insights.length && !conclusion) return null;
  const evidence = conclusion ? [conclusion.evidence, ...insights] : insights;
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
          names={[left.name, right.name]}
          rows={conclusion.measures.map(({ label, unit, values }) => ({
            label,
            values: values.map((value) =>
              value === null
                ? "—"
                : unit === "percent"
                  ? `${number(value, 1)}%`
                  : money(value, left.report?.currency),
            ) as PairRow["values"],
          }))}
        />
      )}
    </section>
  );
}

function Evidence({ label, insights }: { label: string; insights: Insight[] }) {
  return (
    <details className={styles.evidence}>
      <summary>{label}</summary>
      {insights.map((insight) => (
        <div key={insight.id}>
          <p>{insight.text}</p>
          {insight.calculations.map((line, index) => (
            <p key={index}>{line}</p>
          ))}
          {insight.sources.map(({ company, report }) => (
            <p key={`${company}-${report.id}`}>
              {company} · {date(report.period_start)}–{date(report.period_end)}{" "}
              · {reportLabel(report.type)} · {report.currency} ·{" "}
              <a href={sourceUrl} target="_blank" rel="noreferrer">
                {report.source}
              </a>{" "}
              · pārskats {report.id}
            </p>
          ))}
        </div>
      ))}
      <p>
        Aprēķini raksturo publicētos pārskatus; tie nenosaka izmaiņu cēloņus.
        Peļņa pēc nodokļiem nav naudas plūsma.
      </p>
    </details>
  );
}
