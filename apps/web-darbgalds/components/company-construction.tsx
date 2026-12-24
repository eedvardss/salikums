"use client";

import { date } from "@shared/lib/format";
import {
  constructionColumns,
  constructionFacts,
} from "@shared/lib/construction";
import type { Construction } from "@shared/lib/procurement-extras";
import {
  AboutData,
  Block,
  Empty,
  Status,
  TabTitle,
} from "@shared/components/company-tab-ui";
import { useCompanyConstruction } from "@shared/components/use-company-construction";
import Facts from "./facts";
import table from "./workbench/table.module.css";

function DeclaredYears({ years }: { years: Construction["years"] }) {
  const columns = constructionColumns(years);
  return (
    <Block title="Komersanta deklarētie gada rādītāji">
      <table className={`${table.table} ${table.stacked}`}>
        <thead>
          <tr>
            <th scope="col">Gads</th>
            {columns.map(({ label }) => (
              <th scope="col" key={label} className={table.number}>
                {label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {years.map((row) => (
            <tr key={row.year}>
              <th scope="row">{row.year}</th>
              {columns.map(({ label, short, text }) => (
                <td key={label} className={table.number} data-label={short}>
                  {text(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </Block>
  );
}

/** BIS construction-merchant register status and declared annual activity. */
export default function CompanyConstruction({ company }: { company: string }) {
  const { data, error, retry } = useCompanyConstruction(company);
  const register = data?.register;
  return (
    <section aria-label="Būvkomersants">
      <TabTitle>Būvniecība</TabTitle>
      {error && <Status error={error} onRetry={retry} />}
      {!data && !error && <Status loading="Ielādējam būvkomersanta datus…" />}
      {data && (!data.available || !register) && (
        <Empty>Uzņēmums nav atrasts Būvkomersantu reģistrā.</Empty>
      )}
      {data?.available && register && (
        <>
          <Block title="Būvkomersantu reģistrs">
            <Facts facts={constructionFacts(data, register)} />
          </Block>
          {data.years.length > 0 && <DeclaredYears years={data.years} />}
          <AboutData>
            <p>{data.note}</p>
            <ul>
              {data.sources?.map((source) => (
                <li key={source.key}>
                  <a href={source.dataset_url} target="_blank" rel="noreferrer">
                    {source.title}
                  </a>{" "}
                  · BVKB · {source.licence} · kopija {date(source.acquired_at)}
                </li>
              ))}
            </ul>
          </AboutData>
        </>
      )}
    </section>
  );
}
