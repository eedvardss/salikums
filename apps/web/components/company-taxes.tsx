"use client";

import { Info } from "lucide-react";
import type { Profile } from "@shared/lib/types";
import { date, money, number } from "@shared/lib/format";
import { withheldNote } from "@shared/lib/taxes";
import ScrollResults from "@shared/components/scroll-results";
import Select from "@shared/components/select";
import { useCompanyTaxes } from "@shared/components/use-company-taxes";
import { useShownRows } from "@shared/components/use-shown-rows";

/** Taxes paid by year or quarter, and VID's rating of the taxpayer. */
export default function CompanyTaxes({
  taxes,
  rating,
  quarterly,
}: {
  taxes: Profile["taxes"];
  rating: Profile["rating"];
  quarterly?: Profile["sections"][number];
}) {
  const { period, choosePeriod, periods, periodLabel, rows, columns } =
    useCompanyTaxes(taxes, quarterly);
  const { shown, hasMore, loadMore } = useShownRows(rows, [
    period,
    taxes,
    quarterly?.rows,
  ]);
  return (
    <div className="tax-content">
      <div className="tax-toolbar">
        {rating && (
          <div className="tax-rating-compact">
            <span
              className={`tax-grade ${rating.value === "A" ? "tax-grade-good" : ""}`}
              aria-label={`VID reitings ${rating.value}`}
            >
              {rating.value}
            </span>
            <div>
              <strong>{rating.description || "VID reitings"}</strong>
              <span>VID reitings · {date(rating.date)}</span>
            </div>
          </div>
        )}
        {periods.length > 0 && (
          <Select
            label="Nodokļu periods"
            value={period}
            onValueChange={(value) => choosePeriod(value as typeof period)}
            options={periods}
          />
        )}
      </div>
      {rows.length ? (
        <ScrollResults
          label="Nodokļu maksājumi"
          hasMore={hasMore}
          onLoadMore={loadMore}
          resetKey={period}
        >
          <table className="annual-table tax-table">
            <thead>
              <tr>
                <th scope="col">{periodLabel}</th>
                {columns.map(({ label, title }) => (
                  <th scope="col" key={label}>
                    {title ? <abbr title={title}>{label}</abbr> : label}
                  </th>
                ))}
                <th scope="col">Vid. darbinieki</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((row, i) => (
                <tr key={`${row.period}-${i}`}>
                  <th scope="row">{row.period}</th>
                  {columns.map(({ label, value, withheld }) => {
                    if (withheld?.(row))
                      return (
                        <td
                          key={label}
                          className="withheld"
                          title={withheldNote}
                        >
                          paslēpts
                        </td>
                      );
                    const amount = value(row);
                    return (
                      <td
                        key={label}
                        className={
                          amount !== null && amount < 0 ? "negative" : ""
                        }
                      >
                        {money(amount)}
                      </td>
                    );
                  })}
                  <td>{number(row.employees, 2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollResults>
      ) : (
        <p className="empty-inline">Nodokļu maksājumu dati nav pieejami.</p>
      )}
      <details className="statement-info">
        <summary>
          <Info size={13} /> Par nodokļu datiem
        </summary>
        <p>
          Avots: VID. Darbinieki — vidējais nodarbināto skaits periodā; tas var
          atšķirties no gada pārskata. Summas pārrēķinātas no tūkstošiem EUR. —
          nav datu; 0 — publicēta nulle; „paslēpts” — {withheldNote}
        </p>
      </details>
    </div>
  );
}
