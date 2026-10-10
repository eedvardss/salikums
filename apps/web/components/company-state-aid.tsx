"use client";

import { useEffect, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { date, money, number, plural } from "@/lib/format";
import {
  aidFacts,
  institutionTitle,
  programmeTitle,
  projectTitle,
  registerUrl,
  yearBars,
  type AidItem,
  type StateAid,
} from "@/lib/state-aid";
import styles from "./company-state-aid.module.css";

const failure = "Valsts atbalsta datus neizdevās ielādēt.";
const itemsShown = 10;

function Item({ item }: { item: AidItem }) {
  const project = projectTitle(item);
  return (
    <li>
      <div>
        <strong>{item.institution_short || item.institution}</strong>
        <span className={styles.programme}>
          {programmeTitle(item.programme)}
        </span>
        {project && <small className={styles.clamp}>{project}</small>}
        <small>{aidFacts(item).join(" · ")}</small>
      </div>
      <span>
        <b>{money(item.amount)}</b>
        <small>{date(item.assigned_on)}</small>
      </span>
    </li>
  );
}

/** De minimis aid: what each provider granted, by programme and year, from the Finance Ministry register. */
export default function CompanyStateAid({ company }: { company: string }) {
  const [data, setData] = useState<StateAid | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [allItems, setAllItems] = useState(false);
  useEffect(() => {
    const abort = new AbortController();
    setError("");
    fetch(`/api/v1/companies/${company}/state-aid`, { signal: abort.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error(failure);
        return (await response.json()) as StateAid;
      })
      .then((result) => {
        if (!abort.signal.aborted) setData(result);
      })
      .catch(() => {
        if (!abort.signal.aborted) setError(failure);
      });
    return () => abort.abort();
  }, [company, attempt]);

  const bars = data ? yearBars(data.years) : [];
  const source = data?.source;
  return (
    <section className={styles.aid} aria-labelledby="state-aid-title">
      <div className="section-title">
        <h2 id="state-aid-title">Valsts atbalsts</h2>
        {data?.available && data.total > 0 && (
          <span>
            {number(data.total)} {plural(data.total, "ieraksts", "ieraksti")}
          </span>
        )}
      </div>
      {error && (
        <p role="alert" className="empty-inline">
          {error}{" "}
          <button
            className="text-action"
            onClick={() => setAttempt((n) => n + 1)}
          >
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      {!data && !error && (
        <p role="status" className="empty-inline">
          Ielādējam valsts atbalsta datus…
        </p>
      )}
      {data && !data.available && (
        <p className="empty-inline">
          De minimis atbalsta dati vēl nav importēti.
        </p>
      )}
      {data?.available && data.total === 0 && (
        <p className="empty-inline">
          Finanšu ministrijas de minimis reģistrā šim uzņēmumam ierakstu nav.
        </p>
      )}
      {data?.available && data.total > 0 && (
        <>
          <p className={styles.intro}>
            De minimis atbalsts, ko atbalsta sniedzēji piešķīruši šim uzņēmumam
            kārtējā un divos iepriekšējos fiskālajos gados.
          </p>
          <dl className={styles.totals}>
            <div>
              <dt>Piešķirtais atbalsts</dt>
              <dd>{money(Math.round(data.amount))}</dd>
            </div>
            <div>
              <dt>Ieraksti</dt>
              <dd>{number(data.total)}</dd>
            </div>
            <div>
              <dt>Piešķīrēji</dt>
              <dd>{number(data.institutions.length)}</dd>
            </div>
            <div>
              <dt>Pēdējais piešķīrums</dt>
              <dd>{date(data.latest_assigned_on)}</dd>
            </div>
          </dl>
          {bars.length > 1 && (
            <div className={styles.block}>
              <h3>Pa gadiem</h3>
              <ol className={styles.years}>
                {bars.map((bar) => (
                  <li key={bar.year}>
                    <span>{bar.year}</span>
                    <span className={styles.track}>
                      <i style={{ width: `${bar.width}%` }} />
                    </span>
                    <b>{money(Math.round(bar.amount))}</b>
                    <small>
                      {number(bar.records)}{" "}
                      {plural(bar.records, "ieraksts", "ieraksti")}
                    </small>
                  </li>
                ))}
              </ol>
            </div>
          )}
          <div className={styles.block}>
            <h3>Pēc piešķīrēja un programmas</h3>
            {data.institutions.map((group) => (
              <div key={group.institution} className={styles.group}>
                <div className={styles.groupHead}>
                  <strong>{institutionTitle(group)}</strong>
                  <span>{money(Math.round(group.amount))}</span>
                </div>
                <ul className={styles.programmes}>
                  {group.programmes.map((p) => (
                    <li key={p.programme ?? ""}>
                      <span>{programmeTitle(p.programme)}</span>
                      <span>
                        {money(Math.round(p.amount))}
                        <small>
                          {number(p.records)}{" "}
                          {plural(p.records, "ieraksts", "ieraksti")}
                        </small>
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
          <div className={styles.block}>
            <h3>
              Atbalsta ieraksti
              {data.items.length < data.total && (
                <span className={styles.count}>
                  jaunākie {number(data.items.length)} no {number(data.total)}
                </span>
              )}
            </h3>
            <ul className={styles.items}>
              {(allItems ? data.items : data.items.slice(0, itemsShown)).map(
                (item) => (
                  <Item key={item.id} item={item} />
                ),
              )}
            </ul>
            {data.items.length > itemsShown && (
              <button
                className="text-action"
                onClick={() => setAllItems((v) => !v)}
              >
                {allItems
                  ? "Rādīt mazāk"
                  : `Rādīt visus (${number(data.items.length)})`}
              </button>
            )}
          </div>
        </>
      )}
      {data?.available && source && (
        <details className="registry-source">
          <summary>Par datiem</summary>
          {data.notes.map((note) => (
            <p key={note}>{note}</p>
          ))}
          <p>
            <a href={source.dataset_url} target="_blank" rel="noreferrer">
              {source.title}
            </a>{" "}
            · {source.publisher} · {source.licence_id} · reģistra eksports{" "}
            {date(source.source_modified_at || source.acquired_at)}
            {source.latest_assigned_on &&
              `, jaunākais piešķīrums ${date(source.latest_assigned_on)}`}
            .
          </p>
          <p>
            <a href={registerUrl} target="_blank" rel="noreferrer">
              Pārbaudīt Finanšu ministrijas meklētājā
              <ArrowUpRight size={11} aria-hidden="true" />
            </a>
          </p>
        </details>
      )}
    </section>
  );
}
