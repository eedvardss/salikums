import { number } from "../../lib/format";
import {
  wageChangeText,
  wagePeriod,
  wageUnavailable,
  wageUnavailableLabel,
  type WagePoint,
} from "../../lib/wages";
import { classes } from "@design/company-wages";

/** Every period behind the chart, newest first. */
export function WageHistory({ rows }: { rows: WagePoint[] }) {
  return (
    <details className={classes.details}>
      <summary>Vēsture · {rows.length} periodi</summary>
      <div
        className={classes.history}
        role="region"
        tabIndex={0}
        aria-label="Algas aplēses vēstures tabula"
      >
        <table className={classes.table}>
          <thead>
            <tr>
              <th scope="col">VID periods</th>
              <th scope="col" className={classes.number}>
                Bruto, €/mēn.
              </th>
              <th scope="col" className={classes.number}>
                Neto, aptuveni
              </th>
              <th scope="col" className={classes.number}>
                Izmaiņa
              </th>
              <th scope="col" className={classes.number}>
                VID darbinieki
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((point) => (
              <tr key={point.period}>
                <th scope="row">{wagePeriod(point.period)}</th>
                <td className={classes.number} title={wageUnavailable(point)}>
                  {point.status === "estimated" ? (
                    `≈ ${number(point.estimated_monthly_gross_eur)}`
                  ) : (
                    <span className={classes.unavailable}>
                      {wageUnavailableLabel(point)}
                    </span>
                  )}
                </td>
                <td className={classes.number}>
                  {point.status === "estimated" &&
                  point.estimated_monthly_net_eur != null
                    ? `≈ ${number(point.estimated_monthly_net_eur)}`
                    : "—"}
                </td>
                <td
                  className={classes.number}
                  title={
                    point.change_from
                      ? `Pret ${wagePeriod(point.change_from)}`
                      : undefined
                  }
                >
                  {wageChangeText(point) || "—"}
                </td>
                <td className={classes.number}>{number(point.employees)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
