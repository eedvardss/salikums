"use client";

import { number } from "@shared/lib/format";
import {
  RecordItem,
  RecordSource,
} from "@shared/components/company-records/record-item";
import {
  RecordNotes,
  recordsIntro,
} from "@shared/components/company-records/record-notes";
import { useCompanyRecords } from "@shared/components/company-records/use-company-records";
import styles from "@/design/company-records.module.css";

/** Official decisions, lists, complaints and statuses held under this number. */
export default function CompanyRecords({ company }: { company: string }) {
  const { data, error, retry, loading, groups, total } =
    useCompanyRecords(company);
  return (
    <section
      className={styles.records}
      aria-labelledby="records-title"
      aria-busy={loading}
    >
      <div className="section-title">
        <h2 id="records-title">Lēmumi un statusi</h2>
        {data?.available && <span>{total}</span>}
      </div>
      {loading && (
        <p role="status" className="empty-inline">
          Ielādējam datus…
        </p>
      )}
      {error && (
        <p role="alert" className="empty-inline">
          {error}{" "}
          <button className="text-action" onClick={retry}>
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      {data && !data.available && (
        <p className="empty-inline">Šie dati vēl nav importēti.</p>
      )}
      {data?.available && (
        <>
          <p className={styles.intro}>{recordsIntro}</p>
          {groups.length ? (
            groups.map(({ family, title, items, source }) => (
              <article key={family} className={styles.group}>
                <h3>
                  {title}
                  {items.length > 1 && (
                    <span className={styles.count}>
                      {" "}
                      · {number(items.length)}
                    </span>
                  )}
                </h3>
                <ul className={styles.items}>
                  {items.map((item) => (
                    <RecordItem key={item.id} item={item} />
                  ))}
                </ul>
                <RecordSource source={source} />
              </article>
            ))
          ) : (
            <p className="empty-inline">
              Importētajos sarakstos ar šo reģistrācijas numuru ierakstu nav.
            </p>
          )}
          <details className="registry-source">
            <summary>Par datiem</summary>
            <RecordNotes {...data} />
          </details>
        </>
      )}
    </section>
  );
}
