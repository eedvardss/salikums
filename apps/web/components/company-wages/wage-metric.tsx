import { number } from "@shared/lib/format";
import { factPeriod, type RegisterFact } from "@shared/lib/register-facts";
import {
  wageChange,
  wageChangeText,
  wageNetValue,
  wagePeriod,
  wageUnavailable,
  wageUnavailableLabel,
  wageValue,
  type WagePoint,
} from "@shared/lib/wages";

/** The dated VID minimum-wage list entry shown beside the wage estimate. */
function minWageNote(fact: RegisterFact) {
  return `VID sarakstā ${factPeriod(fact.start_on, fact.end_on)}: vidējā alga ≤ minimālā`;
}

/** Everything known about the estimate, for the tooltip. */
function estimateText(point: WagePoint) {
  const net =
    point.estimated_monthly_net_eur != null
      ? ` (neto, aptuveni ${wageNetValue(point)})`
      : "";
  const changeText = wageChangeText(point);
  const change =
    changeText && point.change_from
      ? ` · ${changeText} pret ${wagePeriod(point.change_from)}`
      : "";
  return `${wagePeriod(point.period)} · ${wageValue(point)}${net}${change}`;
}

/** The wage estimate among the key figures; opens its chart and history. */
export function CompanyWageMetric({
  point,
  minWage,
  year,
  selected,
  onSelect,
}: {
  point: WagePoint | null;
  minWage?: RegisterFact | null;
  year?: number;
  selected: boolean;
  onSelect: () => void;
}) {
  const available =
    point?.status === "estimated" && point.estimated_monthly_gross_eur != null;
  const change = wageChange(point);
  return (
    <button
      className="centrs-metric company-wage-metric"
      aria-pressed={selected}
      aria-controls="company-wage-history"
      onClick={onSelect}
      title={
        (available ? estimateText(point) : wageUnavailable(point)) +
        (minWage ? ` · ${minWageNote(minWage)}` : "")
      }
    >
      <span>Bruto alga, aplēse · VID</span>
      <strong>
        {available ? `≈ ${number(point.estimated_monthly_gross_eur)}` : "—"}
        {available && <small>€/mēn.</small>}
      </strong>
      <span className="centrs-change company-wage-period">
        {point ? wagePeriod(point.period) : year ? `${year}. gads` : ""}
        {change && <span> · {change}</span>}
        {!available && (
          <span>
            {point || year ? " · " : ""}
            {wageUnavailableLabel(point)}
          </span>
        )}
      </span>
      {available && point.estimated_monthly_net_eur != null && (
        <span className="company-wage-net">
          neto, aptuveni ≈ {number(point.estimated_monthly_net_eur)} €
        </span>
      )}
    </button>
  );
}
