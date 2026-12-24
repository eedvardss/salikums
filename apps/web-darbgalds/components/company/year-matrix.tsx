import type { Financial } from "@shared/lib/types";
import { periodCaption } from "@shared/lib/financial";
import {
  reportRows,
  reportsAmountUnit,
  type MatrixMetric,
  type MatrixRow,
  type YearChange,
} from "./matrix-rows";
import styles from "./year-matrix.module.css";

/** Years a narrow box has room for. */
const NARROW_YEARS = 3;

type Choice = {
  metric: MatrixMetric;
  onMetric: (key: MatrixMetric) => void;
  onYear: (reportId: string) => void;
};

/** Key figures by year, oldest first, each with a bar scaled within its row. */
export default function YearMatrix({
  reports,
  rows = reportRows,
  currentId,
  change,
  choice,
}: {
  /** Newest first. */
  reports: Financial[];
  rows?: MatrixRow[];
  /** The report whose column is marked. */
  currentId?: string;
  /** Adds a column with the chosen year's change. */
  change?: YearChange;
  /** Makes the row names and years choose what the page shows. */
  choice?: Choice;
}) {
  const amounts = reportsAmountUnit(reports);
  const years = [...reports].sort((a, b) => a.year - b.year);
  const column = (report: Financial, index: number) => ({
    "data-current": report.id === currentId || undefined,
    "data-older":
      (index < years.length - NARROW_YEARS && report.id !== currentId) ||
      undefined,
  });
  return (
    <div className={styles.box}>
      <table className={styles.matrix}>
        <thead>
          <tr>
            <th scope="col">{amounts.label(reports[0].currency)}</th>
            {years.map((report, index) => (
              <th
                key={report.id}
                scope="col"
                className={choice && styles.choice}
                title={periodCaption(report, reports) ?? undefined}
                {...column(report, index)}
              >
                {choice ? (
                  <button
                    type="button"
                    aria-pressed={report.id === currentId}
                    onClick={() => choice.onYear(report.id)}
                  >
                    {report.year}
                  </button>
                ) : (
                  report.year
                )}
              </th>
            ))}
            {change && (
              <th scope="col" className={styles.change}>
                {change.label}
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            const top = Math.max(
              ...years.map((report) => Math.abs(row.value(report) ?? 0)),
            );
            const name = (
              <>
                <span>{row.label}</span>
                {row.unit && <small> {row.unit}</small>}
                {row.note && <small className={styles.note}>{row.note}</small>}
              </>
            );
            const changed = change?.of(row);
            return (
              <tr key={row.key}>
                <th scope="row" className={choice && styles.choice}>
                  {choice ? (
                    <button
                      type="button"
                      aria-pressed={row.key === choice.metric}
                      onClick={() => choice.onMetric(row.key)}
                    >
                      {name}
                    </button>
                  ) : (
                    name
                  )}
                </th>
                {years.map((report, index) => {
                  const value = row.value(report);
                  return (
                    <td
                      key={report.id}
                      title={row.title(report)}
                      data-negative={(value ?? 0) < 0 || undefined}
                      {...column(report, index)}
                    >
                      {row.text(value, amounts)}
                      <i
                        style={{
                          width: `${value && top ? (Math.abs(value) / top) * 100 : 0}%`,
                        }}
                      />
                    </td>
                  );
                })}
                {change && (
                  <td className={styles.change}>{changed?.text ?? "—"}</td>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
