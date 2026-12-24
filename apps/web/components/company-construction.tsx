"use client";

import { useEffect, useState } from "react";
import { date, number } from "@shared/lib/format";
import {
  eur,
  sharePercent,
  type Construction,
} from "@shared/lib/procurement-extras";
import open from "./open-tenders.module.css";
import styles from "./procurement-extras.module.css";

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
    <div className={open.block}>
      <h3>Komersanta deklarētie gada rādītāji</h3>
      <div className={styles.scroll}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th scope="col">Gads</th>
              <th scope="col">Ieņēmumi</th>
              {detailed && (
                <>
                  <th scope="col">Būvdarbi Latvijā</th>
                  <th scope="col">Būvdarbi ārpus Latvijas</th>
                  <th scope="col">Nodots apakšuzņēmējiem</th>
                </>
              )}
              <th scope="col">Nodarbinātie</th>
            </tr>
          </thead>
          <tbody>
            {years.map((row) => (
              <tr key={row.year}>
                <th scope="row">{row.year}</th>
                <td>{eur(row.revenue)}</td>
                {detailed && (
                  <>
                    <td>{eur(row.works_lv)}</td>
                    <td>{eur(row.works_abroad)}</td>
                    <td>{sharePercent(row.subcontracted_share) ?? dash}</td>
                  </>
                )}
                <td>{row.staff != null ? number(row.staff) : dash}</td>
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
  const [data, setData] = useState<Construction | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    setError("");
    fetch(`/api/v1/companies/${company}/construction`, { signal: abort.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error(failure);
        return (await response.json()) as Construction;
      })
      .then((result) => {
        if (!abort.signal.aborted) setData(result);
      })
      .catch(() => {
        if (!abort.signal.aborted) setError(failure);
      });
    return () => abort.abort();
  }, [company, attempt]);

  if (error)
    return (
      <p role="alert" className="empty-inline">
        {error}{" "}
        <button
          className="text-action"
          onClick={() => setAttempt((n) => n + 1)}
        >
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
        {registerFacts(data, register)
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
