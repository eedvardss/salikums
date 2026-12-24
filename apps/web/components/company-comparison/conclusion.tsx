import type { Financial, Profile } from "@shared/lib/types";
import { pairConclusion } from "@shared/lib/company-pair";
import {
  companyInsightName,
  INSIGHT_VERSION,
} from "@shared/lib/financial-insights";
import { Evidence } from "@shared/components/company-comparison/evidence";
import { date } from "@shared/lib/format";

/** A report for a calendar year needs no dates beside its conclusion. */
const isCalendarYear = (report?: Financial) =>
  report?.period_start?.slice(5) === "01-01" &&
  report.period_end?.slice(5) === "12-31";

/** What the two reports say together, with the working behind it. */
export default function Conclusion({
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
  const names = [left, right].map(({ company }) => companyInsightName(company));
  return (
    <section
      className="financial-insights comparison-insights"
      data-rule-version={INSIGHT_VERSION}
      aria-label="Finanšu kopsavilkums"
    >
      {!isCalendarYear(leftReport) && (
        <div className="insight-heading">
          <h3>Kopsavilkums</h3>
          <span>
            {date(leftReport?.period_start)}–{date(leftReport?.period_end)}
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
                    <span>{names[i]}</span>
                    <strong>{figure(value, measure.unit)}</strong>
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
      <Evidence
        key={`${leftReport?.id}-${rightReport?.id}`}
        label={conclusion ? "Pamatojums un avoti" : "Aprēķini un avoti"}
        insights={evidence}
      />
    </section>
  );
}
