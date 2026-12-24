"use client";

import {
  wageNetValue,
  wagePeriod,
  wageUnavailable,
  wageValue,
  type Wages,
} from "@shared/lib/wages";
import { factPeriod, type RegisterFact } from "@shared/lib/register-facts";
import { useWageHistory } from "@shared/components/company-wages/use-wage-history";
import { WageChart } from "@shared/components/company-wages/wage-chart";
import { WageHistory } from "@shared/components/company-wages/wage-history";
import Switch from "./switch";
import {
  GrossWageMethod,
  NetWageMethod,
} from "@shared/components/company-wages/wage-method";
import styles from "@design/company-wages.module.css";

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
      className={styles.wages}
      aria-label="VID vidējās bruto algas aplēse un vēsture"
    >
      <div className={styles.toolbar}>
        {(current || year) && (
          <p>
            {current?.status === "estimated" && (
              <strong>{wageValue(current)} </strong>
            )}
            {current
              ? wagePeriod(current.period)
              : `${year}. gads, VID dati nav pieejami`}
            {current?.estimated_monthly_net_eur != null &&
              `, neto aptuveni ${wageNetValue(current)}`}
            {change &&
              current?.change_from &&
              `, ${change} pret ${wagePeriod(current.change_from)}`}
          </p>
        )}
        {kinds.length > 1 && (
          <Switch
            label="VID algas vēstures periods"
            value={kind}
            onChange={setKind}
            options={[
              { value: "quarter", label: "Pa ceturkšņiem" },
              { value: "annual", label: "Pa gadiem" },
            ]}
          />
        )}
      </div>
      {minWage && (
        <p className={styles.minimum}>
          VID darba devēju sarakstā par{" "}
          {factPeriod(minWage.start_on, minWage.end_on)}: darbinieku vidējais
          mēneša atalgojums ir minimālās mēneša darba algas apmērā vai mazāks.
          Tas ir VID publicēts fakts, nevis šī aplēse.
        </p>
      )}
      {points.some((point) => point.value != null) ? (
        <WageChart points={points} kind={kind} marked={current} />
      ) : (
        <p className="empty-inline">{wageUnavailable(current)}</p>
      )}
      <div className={styles.disclosures}>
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
