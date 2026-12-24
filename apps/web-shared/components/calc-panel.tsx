import type { ReactNode } from "react";
import styles from "@design/calc-panel.module.css";

export { styles as calc };

/**
 * "Kā aprēķināts" body shared by highlights, industry ratios and the risk indicator:
 * the rule and its result first, then the inputs as quiet rows, then one source line.
 */
export function CalcPanel({ children }: { children: ReactNode }) {
  return <div className={styles.panel}>{children}</div>;
}

/** The rule in words or symbols, and the outcome for this company, emphasised. */
export function CalcResult({
  formula,
  result,
}: {
  formula: ReactNode;
  result?: ReactNode;
}) {
  return (
    <div className={styles.result}>
      <p className={styles.formula}>{formula}</p>
      {result && <p className={styles.value}>{result}</p>}
    </div>
  );
}

export type CalcInput = {
  key: string;
  label: ReactNode;
  /** The statement or source the figure comes from ("Bilance"). */
  origin?: ReactNode;
  period?: ReactNode;
  value: ReactNode;
};

/** One row per figure: name and statement, period, value; no table header to read past. */
export function CalcInputs({
  inputs,
  caption,
}: {
  inputs: CalcInput[];
  caption: string;
}) {
  if (!inputs.length) return null;
  return (
    <dl className={styles.inputs} aria-label={caption}>
      {inputs.map((input) => (
        <div key={input.key}>
          <dt>
            {input.label}
            {input.origin && <small>{input.origin}</small>}
          </dt>
          <dd className={styles.period}>{input.period}</dd>
          <dd className={styles.amount}>{input.value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** A labelled line of small chips, e.g. the peer distribution. */
export function CalcChips({
  label,
  chips,
  note,
}: {
  label: ReactNode;
  chips: [string, ReactNode][];
  note?: ReactNode;
}) {
  return (
    <div className={styles.chips}>
      <span className={styles.chipsLabel}>{label}</span>
      <ul>
        {chips.map(([name, value]) => (
          <li key={name}>
            <span>{name}</span> {value}
          </li>
        ))}
      </ul>
      {note && <span className={styles.chipsNote}>{note}</span>}
    </div>
  );
}

/** Notes and the source report in quiet type under a hairline. */
export function CalcFoot({ children }: { children: ReactNode }) {
  return <div className={styles.foot}>{children}</div>;
}
