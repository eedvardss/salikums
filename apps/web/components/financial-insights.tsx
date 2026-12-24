import {
  financialInsights,
  comparisonConclusion,
  INSIGHT_VERSION,
  type InsightSubject,
} from "@shared/lib/financial-insights";
import { date, reportLabel, number, money } from "@shared/lib/format";

const sourceUrl = "https://data.gov.lv/dati/dataset/gada-parskatu-finansu-dati";
export default function FinancialInsights({
  left,
  right,
}: {
  left: InsightSubject;
  right?: InsightSubject;
}) {
  const insights = financialInsights(left, right);
  const conclusion = right ? comparisonConclusion(left, right) : null;
  const evidence = conclusion ? [conclusion.evidence, ...insights] : insights;
  if (!insights.length && !conclusion) return null;
  return (
    <section
      className={`financial-insights ${right ? "comparison-insights" : ""}`}
      data-rule-version={INSIGHT_VERSION}
      aria-label="Finanšu kopsavilkums"
    >
      {(!right ||
        left.report?.period_start?.slice(5) !== "01-01" ||
        left.report?.period_end?.slice(5) !== "12-31") && (
        <div className="insight-heading">
          <h3>Kopsavilkums</h3>
          <span>
            {date(left.report?.period_start)}–{date(left.report?.period_end)}
          </span>
        </div>
      )}
      {conclusion ? (
        <>
          <h2 className="comparison-conclusion">{conclusion.title}</h2>
          <p className="conclusion-explanation">{conclusion.explanation}</p>
          <div className="conclusion-measures">
            {conclusion.measures.map((measure) => (
              <div className="conclusion-measure" key={measure.label}>
                <h3>{measure.label}</h3>
                {measure.values.map((value, i) => (
                  <div
                    className={`measure-value company-color-${i + 1}`}
                    key={i}
                  >
                    <span>{i === 0 ? left.name : right!.name}</span>
                    <strong>
                      {value === null
                        ? "—"
                        : measure.unit === "percent"
                          ? `${number(value, 1)}%`
                          : money(value, left.report?.currency)}
                    </strong>
                  </div>
                ))}
              </div>
            ))}
          </div>
        </>
      ) : (
        <ul>
          {insights.map((insight) => (
            <li key={insight.id}>
              <p>{insight.text}</p>
            </li>
          ))}
        </ul>
      )}
      <details
        key={insights
          .map((i) => i.sources.map((s) => s.report.id).join("-"))
          .join("-")}
        className="insight-details"
      >
        <summary>
          {conclusion ? "Pamatojums un avoti" : "Aprēķini un avoti"}
        </summary>
        {evidence.map((insight) => (
          <div key={insight.id}>
            <p>{insight.text}</p>
            {insight.calculations.map((line, i) => (
              <p className="insight-formula" key={i}>
                {line}
              </p>
            ))}
            {insight.sources.map((s) => (
              <p className="insight-source" key={`${s.company}-${s.report.id}`}>
                {s.company} · {date(s.report.period_start)}–
                {date(s.report.period_end)} · {reportLabel(s.report.type)} ·{" "}
                {s.report.currency} ·{" "}
                <a href={sourceUrl} target="_blank" rel="noreferrer">
                  {s.report.source}
                </a>{" "}
                · pārskats {s.report.id}
              </p>
            ))}
          </div>
        ))}
        <p className="insight-source">
          Aprēķini raksturo publicētos pārskatus; tie nenosaka izmaiņu cēloņus.
          Peļņa pēc nodokļiem nav naudas plūsma.
        </p>
      </details>
    </section>
  );
}
