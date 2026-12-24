import { ChevronDown, Gauge } from "lucide-react";
import {
  ALTMAN_VERSION,
  scoreText,
  zoneLabels,
  type Altman,
} from "@shared/lib/risk-indicator";
import { periodLabel, reportContext } from "@shared/lib/financial-highlights";
import { CalcPanel } from "@shared/components/calc-panel";
import {
  AltmanCalculation,
  ZoneScale,
} from "@shared/components/risk-indicator/altman-calculation";
import highlights from "@design/financial-highlights.module.css";
import { SectionHeading } from "@design/section-heading";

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
      <SectionHeading
        id="risk-title"
        title="Statistiskais rādītājs"
        meta={reportContext(report)}
      />
      <ul className={highlights.list}>
        <li data-tone={altman.zone === "distress" ? "negative" : undefined}>
          <details className={highlights.item}>
            <summary>
              <Gauge size={16} aria-hidden={true} className={highlights.icon} />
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
              <AltmanCalculation altman={altman} onOpenReport={onOpenReport} />
            </CalcPanel>
          </details>
        </li>
      </ul>
    </section>
  );
}
