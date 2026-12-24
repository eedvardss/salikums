import {
  ALTMAN_VERSION,
  scoreText,
  zoneLabels,
  type Altman,
} from "@shared/lib/risk-indicator";
import { periodLabel } from "@shared/lib/financial-highlights";
import { CalcPanel } from "@shared/components/calc-panel";
import {
  AltmanCalculation,
  ZoneScale,
} from "@shared/components/risk-indicator/altman-calculation";
import styles from "@design/risk-indicator.module.css";

/** Altman Z″ with its zone, and the full calculation on request. */
export function AltmanIndicator({
  altman,
  onOpenReport,
}: {
  altman: Altman;
  onOpenReport: (id: string) => void;
}) {
  return (
    <div data-rule-version={ALTMAN_VERSION}>
      <p className={styles.score}>
        Altman Z″ = {scoreText(altman.score)} · {zoneLabels[altman.zone]}
      </p>
      <ZoneScale score={altman.score} />
      <details className={styles.how}>
        <summary>Kā aprēķināts, {periodLabel(altman.report)}</summary>
        <CalcPanel>
          <AltmanCalculation altman={altman} onOpenReport={onOpenReport} />
        </CalcPanel>
      </details>
    </div>
  );
}
