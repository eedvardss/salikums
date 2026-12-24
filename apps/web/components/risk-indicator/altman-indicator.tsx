import { ChevronDown, Gauge } from "lucide-react";
import {
  ALTMAN_VERSION,
  GREY,
  SAFE,
  WEIGHTS,
  ratioText,
  scoreText,
  zoneLabels,
  zoneOf,
  type Altman,
  type AltmanTerm,
} from "@shared/lib/risk-indicator";
import { periodLabel, signedNumber } from "@shared/lib/financial-highlights";
import { statementName } from "@shared/lib/financial";
import { date, number, reportLabel } from "@shared/lib/format";
import { onPlainClick } from "@shared/lib/plain-click";
import highlights from "../financial-highlights.module.css";
import {
  CalcFoot,
  CalcInputs,
  CalcPanel,
  CalcResult,
  calc,
} from "@shared/components/calc-panel";
import styles from "../risk-indicator.module.css";

const sourceUrl = "https://data.gov.lv/dati/dataset/gada-parskatu-finansu-dati";

/** Altman Z″ with its zone, and the full calculation on request. */
export function AltmanIndicator({
  altman,
  onOpenReport,
}: {
  altman: Altman;
  onOpenReport: (id: string) => void;
}) {
  const { report } = altman;
  return (
    <section
      className={highlights.highlights}
      aria-labelledby="risk-title"
      data-rule-version={ALTMAN_VERSION}
    >
      <div className={highlights.heading}>
        <h2 id="risk-title">Statistiskais rādītājs</h2>
        <span>
          {periodLabel(report)} · {reportLabel(report.type)} · {report.currency}
        </span>
      </div>
      <ul className={highlights.list}>
        <li data-tone={altman.zone === "distress" ? "negative" : undefined}>
          <details className={highlights.item}>
            <summary>
              <Gauge size={15} aria-hidden={true} className={highlights.icon} />
              <span className={highlights.text}>
                Altman Z″ = {scoreText(altman.score)} ·{" "}
                {zoneLabels[altman.zone]}
              </span>
              <span className={highlights.period}>{periodLabel(report)}</span>
              <span className={highlights.how}>
                Kā aprēķināts
                <ChevronDown size={13} aria-hidden="true" />
              </span>
            </summary>
            <CalcPanel>
              <ZoneScale score={altman.score} />
              <CalcResult
                formula={
                  <>
                    Z″ = {number(WEIGHTS.x1, 2)}·X1 + {number(WEIGHTS.x2, 2)}·X2
                    + {number(WEIGHTS.x3, 2)}·X3 + {number(WEIGHTS.x4, 2)}·X4
                  </>
                }
                result={
                  <>
                    Z″ ={" "}
                    {altman.terms
                      .map((t) => signedNumber(t.contribution, 3))
                      .join(" + ")
                      .replace(/\+ −/g, "− ")}{" "}
                    = {scoreText(altman.score)}
                  </>
                }
              />
              {altman.terms.map((term) => (
                <TermCalculation
                  key={term.key}
                  term={term}
                  currency={report.currency}
                />
              ))}
              <MethodNotes altman={altman} onOpenReport={onOpenReport} />
            </CalcPanel>
          </details>
        </li>
      </ul>
    </section>
  );
}

/** One of X1–X4: its ratio, weight and the reported figures behind it. */
function TermCalculation({
  term,
  currency,
}: {
  term: AltmanTerm;
  currency: string;
}) {
  return (
    <div className={styles.term}>
      <p className={calc.formula}>
        <strong>{term.key.toUpperCase()}</strong> · {term.name}:{" "}
        {term.expression} = {ratioText(term.ratio)} × {number(term.weight, 2)} ={" "}
        {signedNumber(term.contribution, 3)}
      </p>
      <CalcInputs
        caption={`${term.key.toUpperCase()} dati`}
        inputs={term.inputs.map((input) => ({
          key: input.field,
          label: input.label,
          origin: input.origin || statementName(input.field),
          period: input.period,
          value: `${signedNumber(
            input.value,
            Number.isInteger(input.value) ? 0 : 2,
          )} ${currency}`,
        }))}
      />
    </div>
  );
}

/** The zones, the model's limits and the source report. */
function MethodNotes({
  altman,
  onOpenReport,
}: {
  altman: Altman;
  onOpenReport: (id: string) => void;
}) {
  const { report } = altman;
  const submitted = String(report.raw?.metadata?.created_at || "");
  return (
    <CalcFoot>
      <p>
        Zonas: virs {number(SAFE, 1)} drošā, {number(GREY, 1)}–{number(SAFE, 1)}{" "}
        pelēkā, zem {number(GREY, 1)} grūtību (modeļa autora nosaukumi, nevis
        vērtējums).
      </p>
      {altman.notes.map((note) => (
        <p key={note}>{note}</p>
      ))}
      <p>
        Altman Z″ (1995) veidots ASV uzņēmumiem un Latvijā nav validēts;
        statistisks rādītājs no viena gada pārskata, nevis kredītreitings.
      </p>
      <p>
        {date(report.period_start)}–{date(report.period_end)} ·{" "}
        {reportLabel(report.type)} · {report.currency}
        {/^\d{4}-\d{2}-\d{2}/.test(submitted) &&
          ` · iesniegts ${date(submitted.slice(0, 10))}`}{" "}
        ·{" "}
        <a href={sourceUrl} target="_blank" rel="noreferrer">
          {report.source}
        </a>{" "}
        · pārskats {report.id} ·{" "}
        <a
          href="?section=reports#details"
          onClick={(event) =>
            onPlainClick(event, () => onOpenReport(report.id))
          }
        >
          Atvērt pārskatu
        </a>
      </p>
    </CalcFoot>
  );
}

const SCALE_MAX = 4;
const position = (score: number) =>
  `${Math.min(100, Math.max(0, (score / SCALE_MAX) * 100))}%`;

/** The score on the model's three zones, drawn to scale up to Z″ = 4. */
function ZoneScale({ score }: { score: number }) {
  return (
    <div
      className={styles.scale}
      role="img"
      aria-label={`Z″ ${scoreText(score)}: ${zoneLabels[zoneOf(score)]}`}
    >
      <div className={styles.track}>
        <span data-zone="distress" style={{ flex: GREY }} />
        <span data-zone="grey" style={{ flex: SAFE - GREY }} />
        <span data-zone="safe" style={{ flex: SCALE_MAX - SAFE }} />
        <i style={{ left: position(score) }} />
      </div>
      <div className={styles.limits} aria-hidden="true">
        <span style={{ flex: GREY }}>Grūtību &lt; {number(GREY, 1)}</span>
        <span style={{ flex: SAFE - GREY }}>
          Pelēkā {number(GREY, 1)}–{number(SAFE, 1)}
        </span>
        <span style={{ flex: SCALE_MAX - SAFE }}>
          Drošā &gt; {number(SAFE, 1)}
        </span>
      </div>
    </div>
  );
}
