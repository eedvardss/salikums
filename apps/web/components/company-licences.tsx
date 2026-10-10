"use client";

import { useEffect, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { number, plural } from "@/lib/format";
import {
  displayNumber,
  familySummary,
  kindLabel,
  licenceFacts,
  sourceCaption,
  statusDate,
  statusTone,
  type CompanyLicences as Result,
  type Licence,
  type LicenceSource,
} from "@/lib/licences";
import styles from "./company-licences.module.css";

const failure = "Licenču datus neizdevās ielādēt.";
const MORE = 25;

/** Licences and registrations held under this exact registration number. */
export default function CompanyLicences({ company }: { company: string }) {
  const [data, setData] = useState<Result | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  // Records loaded beyond the first page of a source, and the source being loaded.
  const [more, setMore] = useState<Record<string, Licence[]>>({});
  const [loading, setLoading] = useState("");
  useEffect(() => {
    const abort = new AbortController();
    setBusy(true);
    setError("");
    setMore({});
    fetch(`/api/v1/companies/${company}/licences`, { signal: abort.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error(failure);
        return response.json() as Promise<Result>;
      })
      .then((result) => {
        if (!abort.signal.aborted) setData(result);
      })
      .catch(() => {
        if (!abort.signal.aborted) setError(failure);
      })
      .finally(() => {
        if (!abort.signal.aborted) setBusy(false);
      });
    return () => abort.abort();
  }, [company, attempt]);

  async function loadMore(key: string, shown: number) {
    setLoading(key);
    setError("");
    try {
      const response = await fetch(
        `/api/v1/companies/${company}/licences?source=${encodeURIComponent(key)}&offset=${shown}&limit=${MORE}`,
      );
      if (!response.ok) throw new Error(failure);
      const result = (await response.json()) as Result;
      setMore((current) => ({
        ...current,
        [key]: [...(current[key] || []), ...result.items],
      }));
    } catch {
      setError(failure);
    } finally {
      setLoading("");
    }
  }

  const sources = new Map<string, LicenceSource>(
    (data?.sources || []).map((source) => [source.key, source]),
  );
  const publishers = [...new Set(data?.sources.map((s) => s.publisher))];
  return (
    <section
      className={styles.licences}
      aria-labelledby="licences-title"
      aria-busy={busy}
    >
      <div className="section-title">
        <h2 id="licences-title">Licences un reģistrācijas</h2>
        {data?.available && (
          <span>
            {number(data.total)} {plural(data.total, "ieraksts", "ieraksti")}
          </span>
        )}
      </div>
      {busy && !data && (
        <p role="status" className="empty-inline">
          Ielādējam licenču datus…
        </p>
      )}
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
      {data && !data.available && (
        <p className="empty-inline">
          Licenču un reģistrāciju dati vēl nav importēti.
        </p>
      )}
      {data?.available && (
        <>
          <p className={styles.intro}>
            Oficiālo reģistru ieraksti, kuros iestāde norādījusi šo
            reģistrācijas numuru. Statuss un datumi rādīti tā, kā tos publicē
            iestāde.
          </p>
          {data.families.length ? (
            data.families.map((family) => {
              const source = sources.get(family.source);
              const items = [
                ...data.items.filter((item) => item.source === family.source),
                ...(more[family.source] || []),
              ];
              const left = family.total - items.length;
              return (
                <section
                  key={family.source}
                  className={styles.family}
                  aria-label={source?.labels.family || family.source}
                >
                  <div className={styles.familyHead}>
                    <h3>{source?.labels.family || source?.title}</h3>
                    <p>
                      {number(family.total)}{" "}
                      {plural(family.total, "ieraksts", "ieraksti")}
                      {family.total > 1 && <> · {familySummary(family)}</>}
                    </p>
                  </div>
                  <div className={styles.list}>
                    {items.map((item) => {
                      const when = statusDate(item);
                      return (
                        <article key={item.id} className="registry-entry">
                          <header className={styles.header}>
                            <div className={styles.heading}>
                              <h4>
                                {kindLabel(item.kind)} {displayNumber(item)}
                              </h4>
                              <p className={styles.record}>
                                {source?.publisher}
                              </p>
                            </div>
                            <p
                              className={styles.status}
                              data-tone={statusTone(item.status)}
                            >
                              <span className="sr-only">Statuss: </span>
                              {item.status_label}
                              {when && (
                                <span className={styles.when}> {when}</span>
                              )}
                            </p>
                          </header>
                          <dl className={`registry-facts ${styles.facts}`}>
                            <div>
                              <dt>Turētājs reģistrā</dt>
                              <dd>{item.holder_name}</dd>
                            </div>
                            {licenceFacts(item, source).map(
                              ([label, value]) => (
                                <div key={label}>
                                  <dt>{label}</dt>
                                  <dd>{value}</dd>
                                </div>
                              ),
                            )}
                          </dl>
                        </article>
                      );
                    })}
                  </div>
                  {left > 0 && (
                    <button
                      className="text-action"
                      disabled={loading === family.source}
                      onClick={() => loadMore(family.source, items.length)}
                    >
                      {loading === family.source
                        ? "Ielādējam…"
                        : `Rādīt vēl ${Math.min(left, MORE)} no ${number(left)}`}
                    </button>
                  )}
                  {source && (
                    <p className={styles.source}>
                      <a
                        href={source.dataset_url}
                        target="_blank"
                        rel="noreferrer"
                      >
                        {source.title}
                        <ArrowUpRight size={11} aria-hidden="true" />
                      </a>{" "}
                      · {sourceCaption(source)}
                    </p>
                  )}
                </section>
              );
            })
          ) : (
            <p className="empty-inline">
              Importētajos reģistros ({publishers.join(", ")}) ar šo
              reģistrācijas numuru ierakstu nav.
            </p>
          )}
          <details className="registry-source">
            <summary>Par datiem</summary>
            {data.notes.map((note) => (
              <p key={note}>{note}</p>
            ))}
            <ul className={styles.sources}>
              {data.sources.map((source) => (
                <li key={source.key}>
                  <a href={source.dataset_url} target="_blank" rel="noreferrer">
                    {source.title}
                  </a>{" "}
                  · {source.publisher} · {source.licence_id} ·{" "}
                  {number(source.row_count)}{" "}
                  {plural(source.row_count, "ieraksts", "ieraksti")} ·{" "}
                  {sourceCaption(source)}
                </li>
              ))}
            </ul>
          </details>
        </>
      )}
    </section>
  );
}
