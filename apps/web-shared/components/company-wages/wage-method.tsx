import { date, number } from "../../lib/format";
import {
  minimumEmployees,
  wageNetRuleLines,
  type WageNetRules,
  type WagePoint,
} from "../../lib/wages";
import { classes, yearFigure } from "@design/company-wages";

const MAX_RULE_YEARS = 4;

/** Net-pay rules of the tax years shown, newest first: periods of different years differ. */
function rulesByYear(rows: WagePoint[]) {
  const rules = new Map<number, WageNetRules>();
  for (const point of rows)
    if (point.net_rules) rules.set(point.year, point.net_rules);
  return [...rules].sort((a, b) => b[0] - a[0]).slice(0, MAX_RULE_YEARS);
}

/** "Kā aprēķināts neto"; nothing when no shown period has net rules. */
export function NetWageMethod({ rows }: { rows: WagePoint[] }) {
  const ruleYears = rulesByYear(rows);
  if (!ruleYears.length) return null;
  const [, latestRules] = ruleYears[0];
  return (
    <details className={classes.details}>
      <summary>Kā aprēķināts neto</summary>
      <div className={classes.method}>
        <p>
          Neto, aptuveni: vidējā bruto alga mīnus darbinieka sociālās iemaksas
          un iedzīvotāju ienākuma nodoklis pēc attiecīgā gada noteikumiem.
        </p>
        <ul>
          {ruleYears.map(([year, rules]) => (
            <li key={year}>
              <strong>{year}. gads:</strong> {wageNetRuleLines(rules).join(" ")}
              {rules.differentiated_minimum_applied &&
                " Darba devēji augstākai algai piemēroja mazāku (diferencēto) minimumu, tāpēc neto šim gadam var būt pārvērtēts."}
            </li>
          ))}
          {latestRules.assumptions.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
        <p className={classes.source}>
          <a href={latestRules.source_url} target="_blank" rel="noreferrer">
            VID: IIN izmaiņas ↗
          </a>
        </p>
      </div>
    </details>
  );
}

/** "Aprēķins un avots": how the gross estimate is made and what limits it. */
export function GrossWageMethod({
  source,
  invalidRecords,
}: {
  /** The period whose rate, thresholds and sources are quoted. */
  source: WagePoint | null;
  /** Source records left out because their period is unclear. */
  invalidRecords?: number;
}) {
  return (
    <details className={classes.details}>
      <summary>Aprēķins un avots</summary>
      <div className={classes.method}>
        <p>
          Aplēse no samaksātajām sociālajām iemaksām; tā nav uzņēmuma deklarētā
          vidējā alga. Neto ir aptuvens aprēķins no šīs bruto aplēses.
        </p>
        <p>
          VSAOI ÷ kopējā standarta likme ÷ tā paša VID perioda vidējais
          darbinieku skaits ÷ 3 vai 12 mēneši.{" "}
          {source?.standard_contribution_rate != null && (
            <>Likme: {number(source.standard_contribution_rate * 100, 2)}%.</>
          )}
        </p>
        <p>
          VID dati attiecas uz šo juridisko personu, arī tad, ja augšā izvēlēts
          konsolidētais UR pārskats. {yearFigure} rāda izvēlētā gada aplēsi no
          VID datiem; ja gada datu nav, tā rāda šī gada jaunāko pieejamo
          ceturksni ar norādītu periodu. Grafiks saglabā pilno vēsturi.
        </p>
        <p>
          Maksājumu kavējumi, parādi, korekcijas, atšķirīgas iemaksu likmes un
          nepilns darba laiks var ietekmēt rezultātu. Izmaiņa nenozīmē, ka katra
          darbinieka alga ir mainījusies. Trūkstoši periodi netiek savienoti;
          aplēses ar mazāk par {source ? minimumEmployees(source) : 3}{" "}
          darbiniekiem nerādām.
        </p>
        {source && (
          <p className={classes.source}>
            <a href={source.source_url} target="_blank" rel="noreferrer">
              VID avots ↗
            </a>
            {source.method_source_url && (
              <a
                href={source.method_source_url}
                target="_blank"
                rel="noreferrer"
              >
                Iemaksu likme ↗
              </a>
            )}
            <span>
              Datu kopija:{" "}
              {date(source.source_observed_at || source.snapshot_at)}
            </span>
          </p>
        )}
        {!!invalidRecords && (
          <p>
            {invalidRecords} avota ierakstiem periods nav nosakāms; tie nav
            iekļauti vēsturē.
          </p>
        )}
      </div>
    </details>
  );
}
