import { number } from "@shared/lib/format";
import {
  wageChangeText,
  wagePeriod,
  wageUnavailable,
  wageUnavailableLabel,
  type WagePoint,
} from "@shared/lib/wages";

/** Every period behind the chart, newest first. */
export function WageHistory({ rows }: { rows: WagePoint[] }) {
  return (
    <details className="company-wage-details">
      <summary>Vēsture · {rows.length} periodi</summary>
      <div
        className="company-wage-table-scroll"
        role="region"
        tabIndex={0}
        aria-label="Algas aplēses vēstures tabula"
      >
        <table className="company-wage-table">
          <thead>
            <tr>
              <th>VID periods</th>
              <th>Bruto, €/mēn.</th>
              <th>Neto, aptuveni</th>
              <th>Izmaiņa</th>
              <th>VID darbinieki</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((point) => (
              <tr key={point.period}>
                <th scope="row">{wagePeriod(point.period)}</th>
                <td title={wageUnavailable(point)}>
                  {point.status === "estimated" ? (
                    `≈ ${number(point.estimated_monthly_gross_eur)}`
                  ) : (
                    <span className="company-wage-unavailable">
                      {wageUnavailableLabel(point)}
                    </span>
                  )}
                </td>
                <td>
                  {point.status === "estimated" &&
                  point.estimated_monthly_net_eur != null
                    ? `≈ ${number(point.estimated_monthly_net_eur)}`
                    : "—"}
                </td>
                <td
                  title={
                    point.change_from
                      ? `Pret ${wagePeriod(point.change_from)}`
                      : undefined
                  }
                >
                  {wageChangeText(point) || "—"}
                </td>
                <td>{number(point.employees)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
