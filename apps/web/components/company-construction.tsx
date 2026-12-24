"use client";

import { date } from "@shared/lib/format";
import {
  constructionColumns,
  constructionFacts,
} from "@shared/lib/construction";
import type { Construction } from "@shared/lib/procurement-extras";
import { useCompanyConstruction } from "@shared/components/use-company-construction";
import open from "./open-tenders.module.css";
import styles from "./procurement-extras.module.css";

function DeclaredYears({ years }: { years: Construction["years"] }) {
  const columns = constructionColumns(years);
  return (
    <div className={open.block}>
      <h3>Komersanta deklarētie gada rādītāji</h3>
      <div className={styles.scroll}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th scope="col">Gads</th>
              {columns.map(({ label }) => (
                <th scope="col" key={label}>
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {years.map((row) => (
              <tr key={row.year}>
                <th scope="row">{row.year}</th>
                {columns.map(({ label, text }) => (
                  <td key={label}>{text(row)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/** BIS construction-merchant register status and declared annual activity. */
export default function CompanyConstruction({ company }: { company: string }) {
  const { data, error, retry } = useCompanyConstruction(company);
  if (error)
    return (
      <p role="alert" className="empty-inline">
        {error}{" "}
        <button className="text-action" onClick={retry}>
          Mēģināt vēlreiz
        </button>
      </p>
    );
  if (!data)
    return (
      <p role="status" className="empty-inline">
        Ielādējam būvkomersanta datus…
      </p>
    );
  const register = data.register;
  if (!data.available || !register)
    return (
      <p className="empty-inline">
        Uzņēmums nav atrasts Būvkomersantu reģistrā.
      </p>
    );
  return (
    <section className={open.activity} aria-label="Būvkomersants">
      <div className="section-title">
        <h3>Būvkomersantu reģistrs</h3>
      </div>
      <dl className={styles.facts}>
        {constructionFacts(data, register)
          .filter(([, value]) => value)
          .map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
      </dl>
      {data.years.length > 0 && <DeclaredYears years={data.years} />}
      <p className={open.note}>{data.note}</p>
      <p className={open.note}>
        Avots: BVKB ·{" "}
        {data.sources?.map((source, index) => (
          <span key={source.key}>
            {index > 0 && " · "}
            <a href={source.dataset_url} target="_blank" rel="noreferrer">
              {source.title}
            </a>{" "}
            ({source.licence}, kopija {date(source.acquired_at)})
          </span>
        ))}
      </p>
    </section>
  );
}
