import { classes } from "@design/evidence";
import type { Insight } from "../../lib/financial-insights";
import { date, reportLabel } from "../../lib/format";

const sourceUrl = "https://data.gov.lv/dati/dataset/gada-parskatu-finansu-dati";

/** The calculations and source reports behind a conclusion, closed until asked for. */
export function Evidence({
  label,
  insights,
}: {
  label: string;
  insights: Insight[];
}) {
  return (
    <details className={classes.evidence}>
      <summary>{label}</summary>
      {insights.map((insight) => (
        <div key={insight.id}>
          <p>{insight.text}</p>
          {insight.calculations.map((line, index) => (
            <p className={classes.formula} key={index}>
              {line}
            </p>
          ))}
          {insight.sources.map(({ company, report }) => (
            <p className={classes.source} key={`${company}-${report.id}`}>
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
      <p className={classes.source}>
        Aprēķini raksturo publicētos pārskatus; tie nenosaka izmaiņu cēloņus.
        Peļņa pēc nodokļiem nav naudas plūsma.
      </p>
    </details>
  );
}
