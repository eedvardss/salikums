"use client";
import { useState } from "react";
import type { Profile } from "@shared/lib/types";
import { date, money, number } from "@shared/lib/format";
import { quarterlyTaxes } from "@shared/lib/supplemental";
import {
  AboutData,
  Empty,
  Stats,
  TabTitle,
} from "@shared/components/company-tab-ui";
import ScrollResults from "./scroll-results";
import Switch from "./switch";
import { useShownRows } from "@shared/components/use-shown-rows";
import table from "./workbench/table.module.css";

type Section = Profile["sections"][number];
type Period = "annual" | "quarterly";

type TaxRow = {
  period: string;
  total_paid: number | null;
  personal_income_tax: number | null;
  social_insurance: number | null;
  vat_paid: number | null;
  vat_refunded: number | null;
  employees: number | null;
  pay_taxes_withheld?: boolean;
};

const withheldNote =
  "IIN un VSAOI nav rādīti, ja vidējais darbinieku skaits ir mazāks par algas aplēses minimumu vai nav zināms: tie atklātu atsevišķu cilvēku algu.";

const incomeTax = "Iedzīvotāju ienākuma nodoklis";
const social = "Valsts sociālās apdrošināšanas obligātās iemaksas";

/** Taxes paid by year or quarter, and VID's rating of the taxpayer. */
export default function CompanyTaxes({
  taxes,
  rating,
  quarterly,
}: {
  taxes: Profile["taxes"];
  rating: Profile["rating"];
  quarterly?: Section;
}) {
  const [period, setPeriod] = useState<Period>(
    taxes.length ? "annual" : "quarterly",
  );
  const quarters: TaxRow[] = quarterlyTaxes(quarterly?.rows || []);
  const annual: TaxRow[] = [...taxes]
    .sort((a, b) => b.year - a.year)
    .map((row) => ({
      ...row,
      period: String(row.year),
      vat_paid: null,
      vat_refunded: null,
    }));
  const rows = period === "annual" ? annual : quarters;
  return (
    <section aria-labelledby="taxes-title">
      <TabTitle
        id="taxes-title"
        actions={
          annual.length > 0 &&
          quarters.length > 0 && (
            <Switch
              label="Nodokļu periods"
              value={period}
              onChange={setPeriod}
              options={[
                { value: "annual", label: "Pa gadiem" },
                { value: "quarterly", label: "Pa ceturkšņiem" },
              ]}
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
        <TaxTable key={period} rows={rows} annual={period === "annual"} />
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

function TaxTable({ rows, annual }: { rows: TaxRow[]; annual: boolean }) {
  const { shown, hasMore, loadMore } = useShownRows(rows, [rows.length]);
  const hasVat = rows.some(
    (row) => row.vat_paid !== null || row.vat_refunded !== null,
  );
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
            <th scope="col">{annual ? "Gads" : "Ceturksnis"}</th>
            <th scope="col" className={table.number}>
              Nodokļi kopā
            </th>
            <th scope="col" className={table.number}>
              <abbr title={incomeTax}>IIN</abbr>
            </th>
            <th scope="col" className={table.number}>
              <abbr title={social}>VSAOI</abbr>
            </th>
            {hasVat && (
              <>
                <th scope="col" className={table.number}>
                  PVN iemaksa
                </th>
                <th scope="col" className={table.number}>
                  PVN atmaksa
                </th>
              </>
            )}
            <th scope="col" className={table.number}>
              Vid. darbinieki
            </th>
          </tr>
        </thead>
        <tbody>
          {shown.map((row) => (
            <tr key={row.period}>
              <th scope="row">{row.period}</th>
              <Amount label="Kopā" value={row.total_paid} />
              <Amount
                label="IIN"
                value={row.personal_income_tax}
                withheld={row.pay_taxes_withheld}
              />
              <Amount
                label="VSAOI"
                value={row.social_insurance}
                withheld={row.pay_taxes_withheld}
              />
              {hasVat && (
                <>
                  <Amount label="PVN iemaksa" value={row.vat_paid} />
                  <Amount label="PVN atmaksa" value={row.vat_refunded} />
                </>
              )}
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
  /** Left out by us: it would give away single people's pay. */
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
