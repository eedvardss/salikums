"use client";

import { useMemo, useState } from "react";
import {
  wageChangeText,
  wageChartPoints,
  wageForYear,
  wagePeriod,
  wageUnavailable,
  type Wages,
} from "@shared/lib/wages";
import { factPeriod, type RegisterFact } from "@shared/lib/register-facts";
import { WageChart } from "./company-wages/wage-chart";
import { WageHistory } from "./company-wages/wage-history";
import { GrossWageMethod, NetWageMethod } from "./company-wages/wage-method";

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
  const kinds = [...new Set(wages.history.map((point) => point.period_kind))];
  const preferredKind = wageForYear(wages, year)?.period_kind || "annual";
  const [choice, setKind] = useState({ year, kind: preferredKind });
  const chosenKind = choice.year === year ? choice.kind : preferredKind;
  const kind = kinds.includes(chosenKind) ? chosenKind : kinds[0] || chosenKind;
  const rows = useMemo(
    () =>
      wages.history
        .filter((point) => point.period_kind === kind)
        .sort((a, b) => b.period.localeCompare(a.period)),
    [wages.history, kind],
  );
  const points = useMemo(
    () => wageChartPoints(wages.history, kind),
    [wages.history, kind],
  );
  // Of the chosen report year, or simply the latest without one.
  const current =
    year == null ? rows[0] || null : wageForYear(wages, year, kind);
  const change = wageChangeText(current);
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
                onClick={() => setKind({ year, kind: value })}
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
          source={current || rows[0] || wages.latest}
          invalidRecords={wages.invalid_period_records}
        />
      </div>
    </section>
  );
}
