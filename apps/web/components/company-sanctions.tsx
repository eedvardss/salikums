"use client";

import { useEffect, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import {
  checkedLists,
  confirmed,
  entryFacts,
  hiddenNote,
  listDate,
  matchLabel,
  strengthText,
  type CompanySanctions as Result,
  type SanctionsMatch,
  type SanctionsSource,
} from "@/lib/sanctions";
import styles from "./company-sanctions.module.css";

const failure = "Sankciju sarakstu pārbaudi neizdevās ielādēt.";

function Match({
  match,
  source,
}: {
  match: SanctionsMatch;
  source?: SanctionsSource;
}) {
  const { entry, subject } = match;
  return (
    <article className="registry-entry">
      <header className={styles.header}>
        <div className={styles.heading}>
          <h4>{entry.name}</h4>
          {/* A UR link names the role in the facts; the company itself needs no line. */}
          {match.strength !== "register_link" && subject.role !== "company" && (
            <p className={styles.subject}>
              {subject.role_label}: {subject.name}
              {match.matched_name && match.matched_name !== entry.name && (
                <> · sakrīt ar „{match.matched_name}”</>
              )}
            </p>
          )}
        </div>
        <p
          className={styles.badge}
          data-tone={confirmed(match) ? "confirmed" : match.level}
        >
          {matchLabel(match)}
        </p>
      </header>
      <p className={styles.strength}>{strengthText(match)}</p>
      <dl className={`registry-facts ${styles.facts}`}>
        {entryFacts(entry, source).map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {entry.url && (
        <p className={styles.source}>
          <a href={entry.url} target="_blank" rel="noreferrer">
            Oficiālais avots
            <ArrowUpRight size={11} aria-hidden="true" />
          </a>
        </p>
      )}
    </article>
  );
}

/** The company and its UR role holders screened against official sanctions lists. */
export default function CompanySanctions({ company }: { company: string }) {
  const [data, setData] = useState<Result | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    setBusy(true);
    setError("");
    fetch(`/api/v1/companies/${company}/sanctions`, { signal: abort.signal })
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

  const sources = new Map<string, SanctionsSource>(
    (data?.checked || []).map((source) => [source.key, source]),
  );
  const sure = data?.matches.filter(confirmed) || [];
  const possible = data?.matches.filter((m) => !confirmed(m)) || [];
  return (
    <section
      className={styles.sanctions}
      aria-labelledby="sanctions-title"
      aria-busy={busy}
    >
      <div className="section-title">
        <h2 id="sanctions-title">Sankciju saraksti</h2>
      </div>
      {busy && !data && (
        <p role="status" className="empty-inline">
          Pārbaudām sankciju sarakstus…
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
        <p className="empty-inline">Sankciju saraksti vēl nav importēti.</p>
      )}
      {data?.available && (
        <>
          <p className={styles.checked}>
            Uzņēmums, iepriekšējie nosaukumi, amatpersonas, dalībnieki,
            akcionāri un patiesie labuma guvēji. Pārbaudīts pret:{" "}
            {checkedLists(data.checked)}
          </p>
          {sure.length > 0 && (
            <div className={styles.group}>
              <h3 className={styles.groupTitle}>Apstiprinātas atbilstības</h3>
              {sure.map((match) => (
                <Match
                  key={`${match.entry.id}:${match.subject.role}:${match.subject.name}`}
                  match={match}
                  source={sources.get(match.entry.source)}
                />
              ))}
            </div>
          )}
          {possible.length > 0 && (
            <div className={styles.group}>
              <h3 className={styles.groupTitle}>Iespējamas vārda sakritības</h3>
              {possible.map((match) => (
                <Match
                  key={`${match.entry.id}:${match.subject.role}:${match.subject.name}`}
                  match={match}
                  source={sources.get(match.entry.source)}
                />
              ))}
            </div>
          )}
          {!data.matches.length && (
            <p className={styles.none}>
              Atbilstību nav. Tas neapliecina, ka sankciju risku nav.
            </p>
          )}
          {data.counts.hidden > 0 && (
            <p className={styles.hidden}>{hiddenNote(data.counts.hidden)}</p>
          )}
          <details className="registry-source">
            <summary>Par datiem</summary>
            {data.notes.map((note) => (
              <p key={note}>{note}</p>
            ))}
            <ul className={styles.sources}>
              {data.checked.map((source) => (
                <li key={source.key}>
                  <a href={source.url} target="_blank" rel="noreferrer">
                    {source.title}
                  </a>{" "}
                  · {source.publisher} · saraksta datums {listDate(source)} ·
                  kopija iegūta {listDate({ ...source, published_at: null })} ·{" "}
                  <a href={source.licence_url} target="_blank" rel="noreferrer">
                    {source.licence}
                  </a>
                </li>
              ))}
            </ul>
          </details>
        </>
      )}
    </section>
  );
}
