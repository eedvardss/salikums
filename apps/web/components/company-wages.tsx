"use client";

import { wagePeriod, wageUnavailable, type Wages } from "@shared/lib/wages";
import { factPeriod, type RegisterFact } from "@shared/lib/register-facts";
import { useWageHistory } from "@shared/components/company-wages/use-wage-history";
import { WageChart } from "@shared/components/company-wages/wage-chart";
import { WageHistory } from "@shared/components/company-wages/wage-history";
import {
  GrossWageMethod,
  NetWageMethod,
} from "@shared/components/company-wages/wage-method";

/** VID wage estimates of one company by quarter or year, with how they are made. */
export default function CompanyWages({
  wages,
  year,
  minWage,
}: {
  wages: Wages;
  year?: number;
  minWage?: RegisterFact | null;
}) {
  const { kinds, kind, setKind, rows, points, current, change, source } =
    useWageHistory(wages, year);
  return (
    <section
      className="company-wages"
      id="company-wage-history"
      aria-label="VID vidējās bruto algas aplēse un vēsture"
    >
      <div className="centrs-chart-caption">
        <span>Vidējā bruto alga, aplēse</span>
        <span>VID · juridiskā persona</span>
      </div>
      <div className="company-wage-toolbar">
        <div
          className="centrs-chart-switch"
          role="group"
          aria-label="VID algas vēstures periods"
        >
          {(["quarter", "annual"] as const)
            .filter((value) => kinds.includes(value))
            .map((value) => (
              <button
                key={value}
                aria-pressed={kind === value}
                onClick={() => setKind(value)}
              >
                {value === "quarter" ? "Pa ceturkšņiem" : "Pa gadiem"}
              </button>
            ))}
        </div>
        {(current || year) && (
          <p className="company-wage-current">
            <span>
              {current
                ? wagePeriod(current.period)
                : `${year}. gads · VID dati nav pieejami`}
            </span>
            {change && current?.change_from && (
              <span>
                {change} pret {wagePeriod(current.change_from)}
              </span>
            )}
          </p>
        )}
      </div>
      {minWage && (
        <p className="company-wage-flag-line">
          VID darba devēju sarakstā par{" "}
          {factPeriod(minWage.start_on, minWage.end_on)}: darbinieku vidējais
          mēneša atalgojums ir minimālās mēneša darba algas apmērā vai mazāks.
          Tas ir VID publicēts fakts, nevis šī aplēse.
        </p>
      )}
      {points.some((point) => point.value != null) ? (
        <WageChart points={points} kind={kind} marked={current} />
      ) : (
        <p className="empty-inline company-wage-empty">
          {wageUnavailable(current)}
        </p>
      )}
      <div className="company-wage-disclosures">
        {rows.length > 0 && <WageHistory rows={rows} />}
        <NetWageMethod rows={rows} />
        <GrossWageMethod
          source={source}
          invalidRecords={wages.invalid_period_records}
        />
      </div>
    </section>
  );
}
