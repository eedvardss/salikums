import { number } from "@shared/lib/format";
import {
  wageChangeText,
  wagePeriod,
  wageUnavailable,
  wageUnavailableLabel,
  type WagePoint,
} from "@shared/lib/wages";
import styles from "../company-wages.module.css";
import table from "../workbench/table.module.css";

/** Every period behind the chart, newest first. */
export function WageHistory({ rows }: { rows: WagePoint[] }) {
  return (
    <details className={styles.details}>
      <summary>Vēsture · {rows.length} periodi</summary>
      <div
        className={styles.history}
        role="region"
        tabIndex={0}
        aria-label="Algas aplēses vēstures tabula"
      >
        <table className={table.table}>
          <thead>
            <tr>
              <th scope="col">VID periods</th>
              <th scope="col" className={table.number}>
                Bruto, €/mēn.
              </th>
              <th scope="col" className={table.number}>
                Neto, aptuveni
              </th>
              <th scope="col" className={table.number}>
                Izmaiņa
              </th>
              <th scope="col" className={table.number}>
                VID darbinieki
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((point) => (
              <tr key={point.period}>
                <th scope="row">{wagePeriod(point.period)}</th>
                <td className={table.number} title={wageUnavailable(point)}>
                  {point.status === "estimated" ? (
                    `≈ ${number(point.estimated_monthly_gross_eur)}`
                  ) : (
                    <span className={table.quiet}>
                      {wageUnavailableLabel(point)}
                    </span>
                  )}
                </td>
                <td className={table.number}>
                  {point.status === "estimated" &&
                  point.estimated_monthly_net_eur != null
                    ? `≈ ${number(point.estimated_monthly_net_eur)}`
                    : "—"}
                </td>
                <td
                  className={table.number}
                  title={
                    point.change_from
                      ? `Pret ${wagePeriod(point.change_from)}`
                      : undefined
                  }
                >
                  {wageChangeText(point) || "—"}
                </td>
                <td className={table.number}>{number(point.employees)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
