"use client";
import type { Profile } from "@shared/lib/types";
import { date, money, number } from "@shared/lib/format";
import { taxColumns, withheldNote, type TaxRow } from "@shared/lib/taxes";
import {
  AboutData,
  Empty,
  Stats,
  TabTitle,
} from "@shared/components/company-tab-ui";
import ScrollResults from "@shared/components/scroll-results";
import { useCompanyTaxes } from "@shared/components/use-company-taxes";
import { useShownRows } from "@shared/components/use-shown-rows";
import Switch from "./switch";
import table from "./workbench/table.module.css";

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
  return (
    <section aria-labelledby="taxes-title">
      <TabTitle
        id="taxes-title"
        actions={
          periods.length > 0 && (
            <Switch
              label="Nodokļu periods"
              value={period}
              onChange={choosePeriod}
              options={periods}
            />
          )
        }
      >
        Nodokļi
      </TabTitle>
      <Stats
        items={[
          rating && {
            label: "VID reitings",
            value: rating.value,
            hint: [rating.description, date(rating.date)]
              .filter(Boolean)
              .join(", "),
          },
          rows[0]?.total_paid != null && {
            label: `Samaksāts kopā, ${rows[0].period}`,
            value: money(rows[0].total_paid),
          },
          rows[0]?.employees != null && {
            label: `Vidēji darbinieki, ${rows[0].period}`,
            value: number(rows[0].employees, 2),
          },
        ]}
      />
      {rows.length ? (
        <TaxTable
          key={period}
          rows={rows}
          columns={columns}
          periodLabel={periodLabel}
        />
      ) : (
        <Empty>Nodokļu maksājumu dati nav pieejami.</Empty>
      )}
      <AboutData>
        <p>
          Avots: VID. Darbinieki ir vidējais nodarbināto skaits periodā; tas var
          atšķirties no gada pārskata. Summas pārrēķinātas no tūkstošiem EUR.
        </p>
        <p>
          — nozīmē, ka datu nav; 0 ir publicēta nulle. „Paslēpts”:{" "}
          {withheldNote}
        </p>
      </AboutData>
    </section>
  );
}

function TaxTable({
  rows,
  columns,
  periodLabel,
}: {
  rows: TaxRow[];
  columns: ReturnType<typeof taxColumns>;
  periodLabel: string;
}) {
  const { shown, hasMore, loadMore } = useShownRows(rows, [rows.length]);
  return (
    <ScrollResults
      flow
      label="Nodokļu maksājumi"
      hasMore={hasMore}
      onLoadMore={loadMore}
    >
      <table className={`${table.table} ${table.stacked} ${table.largeSums}`}>
        <thead>
          <tr>
            <th scope="col">{periodLabel}</th>
            {columns.map(({ label, title }) => (
              <th scope="col" key={label} className={table.number}>
                {title ? <abbr title={title}>{label}</abbr> : label}
              </th>
            ))}
            <th scope="col" className={table.number}>
              Vid. darbinieki
            </th>
          </tr>
        </thead>
        <tbody>
          {shown.map((row) => (
            <tr key={row.period}>
              <th scope="row">{row.period}</th>
              {columns.map(({ short, value, withheld }) => (
                <Amount
                  key={short}
                  label={short}
                  value={value(row)}
                  withheld={withheld?.(row)}
                />
              ))}
              <td className={table.number} data-label="Darbinieki">
                {number(row.employees, 2)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </ScrollResults>
  );
}

function Amount({
  label,
  value,
  withheld = false,
}: {
  label: string;
  value: number | null;
  withheld?: boolean;
}) {
  if (withheld)
    return (
      <td
        className={`${table.number} ${table.quiet}`}
        data-label={label}
        title={withheldNote}
      >
        paslēpts
      </td>
    );
  return (
    <td
      className={`${table.number} ${value !== null && value < 0 ? table.negative : ""}`}
      data-label={label}
    >
      {money(value)}
    </td>
  );
}
