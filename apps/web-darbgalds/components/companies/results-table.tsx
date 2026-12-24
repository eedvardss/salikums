import Link from "next/link";
import { ArrowLeftRight } from "lucide-react";
import { type DiscoveredCompany, companyContext } from "@shared/lib/discovery";
import { money, number } from "@shared/lib/format";
import {
  type WagePoint,
  wageChange,
  wageChangeTitle,
  wagePeriod,
  wageUnavailable,
  wageValue,
} from "@shared/lib/wages";
import table from "../workbench/table.module.css";

/** The found companies, one row each. */
export default function DiscoveryTable({
  companies,
  year,
  rowProps,
}: {
  companies: DiscoveredCompany[];
  /** Reporting year of the turnover and employee figures. */
  year: number;
  rowProps: (index: number) => object;
}) {
  // Roles are spelled out because the phone layout changes the display types.
  return (
    <table role="table" className={`${table.table} ${table.stacked}`}>
      <caption className="sr-only">
        Uzņēmumi · {year}. gada individuālie pārskati EUR; algas aplēse pēc
        jaunākajiem VID datiem
      </caption>
      <thead role="rowgroup">
        <tr role="row">
          <th role="columnheader">Uzņēmums</th>
          <th role="columnheader" className={table.number}>
            Apgrozījums, {year}
          </th>
          <th role="columnheader" className={table.number}>
            Darbinieki
          </th>
          <th role="columnheader" className={table.number}>
            Bruto alga, VID
          </th>
          <th role="columnheader" className={table.action}>
            <span className="sr-only">Salīdzināt</span>
          </th>
        </tr>
      </thead>
      <tbody role="rowgroup">
        {companies.map((company, index) => (
          <tr role="row" key={company.registration_number} {...rowProps(index)}>
            <th role="rowheader">
              <Link href={`/company/${company.registration_number}`}>
                {company.name}
              </Link>
              <small>{companyContext(company)}</small>
            </th>
            <td role="cell" className={table.number} data-label="Apgrozījums">
              {money(company.turnover, "EUR")}
            </td>
            <td role="cell" className={table.number} data-label="Darbinieki">
              {number(company.employees)}
            </td>
            <td role="cell" className={table.number} data-label="Bruto alga">
              <WageSnapshot point={company.wage_estimate ?? null} />
            </td>
            <td role="cell" className={`${table.action} ${table.phoneHidden}`}>
              <Link
                href={`/compare?left=${company.registration_number}`}
                aria-label={`Salīdzināt ${company.name}`}
                title="Salīdzināt"
              >
                <ArrowLeftRight size={16} />
              </Link>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** The estimate with its period; the change is spelled out on hover. */
function WageSnapshot({ point }: { point: WagePoint | null }) {
  const change = wageChange(point);
  return (
    <span
      title={
        wageUnavailable(point) ||
        `Aplēstā mēneša bruto alga pēc VID datiem. ${wageChangeTitle(point)}`
      }
    >
      {wageValue(point)}
      {point && (
        <small>
          {wagePeriod(point.period)}
          {change && `, ${change}`}
        </small>
      )}
    </span>
  );
}
