"use client";

import { date, number } from "@shared/lib/format";
import {
  eur,
  sharePercent,
  type Construction,
} from "@shared/lib/procurement-extras";
import {
  AboutData,
  Block,
  Empty,
  Status,
  TabTitle,
} from "@shared/components/company-tab-ui";
import { useFetched } from "@shared/components/use-fetched";
import Facts from "./facts";
import table from "./workbench/table.module.css";

const failure = "Būvkomersanta datus neizdevās ielādēt.";
const dash = "—";

function registerFacts(
  data: Construction,
  register: NonNullable<Construction["register"]>,
): [string, string | null][] {
  return [
    [
      "Statuss",
      register.status +
        (register.status_since ? ` kopš ${date(register.status_since)}` : ""),
    ],
    [
      "Kvalifikācijas klase",
      register.class
        ? register.class +
          (register.class_since ? ` no ${date(register.class_since)}` : "")
        : null,
    ],
    [
      "Reģistrēts",
      register.registered_on ? date(register.registered_on) : null,
    ],
    ["Reģistra numurs", register.register_number],
    ["Darbības sfēras", register.areas ? number(register.areas) : null],
    [
      "Sertificēti būvspeciālisti",
      data.specialists != null ? number(data.specialists) : null,
    ],
  ];
}

/** What the company declares each year; works and subcontracting only when stated. */
function DeclaredYears({ years }: { years: Construction["years"] }) {
  const detailed = years.some(
    (y) => y.works_lv != null || y.works_abroad != null,
  );
  return (
    <Block title="Komersanta deklarētie gada rādītāji">
      <table className={`${table.table} ${table.stacked}`}>
        <thead>
          <tr>
            <th scope="col">Gads</th>
            <th scope="col" className={table.number}>
              Ieņēmumi
            </th>
            {detailed && (
              <>
                <th scope="col" className={table.number}>
                  Būvdarbi Latvijā
                </th>
                <th scope="col" className={table.number}>
                  Būvdarbi ārpus Latvijas
                </th>
                <th scope="col" className={table.number}>
                  Nodots apakšuzņēmējiem
                </th>
              </>
            )}
            <th scope="col" className={table.number}>
              Nodarbinātie
            </th>
          </tr>
        </thead>
        <tbody>
          {years.map((row) => (
            <tr key={row.year}>
              <th scope="row">{row.year}</th>
              <td className={table.number} data-label="Ieņēmumi">
                {eur(row.revenue)}
              </td>
              {detailed && (
                <>
                  <td className={table.number} data-label="Latvijā">
                    {eur(row.works_lv)}
                  </td>
                  <td className={table.number} data-label="Ārpus Latvijas">
                    {eur(row.works_abroad)}
                  </td>
                  <td className={table.number} data-label="Apakšuzņēmējiem">
                    {sharePercent(row.subcontracted_share) ?? dash}
                  </td>
                </>
              )}
              <td className={table.number} data-label="Nodarbinātie">
                {row.staff != null ? number(row.staff) : dash}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Block>
  );
}

/** BIS construction-merchant register status and declared annual activity. */
export default function CompanyConstruction({ company }: { company: string }) {
  const { data, error, retry } = useFetched<Construction>(
    `/api/v1/companies/${company}/construction`,
    failure,
  );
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
            <Facts facts={registerFacts(data, register)} />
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
