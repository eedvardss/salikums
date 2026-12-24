"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { date, number, plural } from "@shared/lib/format";
import {
  complaintRole,
  factLine,
  factPeriod,
  factSourceCaption,
  familyTitles,
  statusLine,
  type CompanyRecords as Result,
  type FactFamily,
  type FactSource,
  type RegisterFact,
} from "@shared/lib/register-facts";
import styles from "./company-records.module.css";

const failure = "Lēmumu un statusu datus neizdevās ielādēt.";
const order: FactFamily[] = [
  "min_wage",
  "blacklist",
  "decisions",
  "commitments",
  "complaints",
  "public_benefit",
  "interest_representatives",
];

function SourceLine({ source }: { source?: FactSource }) {
  if (!source) return null;
  return (
    <p className={styles.source}>
      <a href={source.dataset_url} target="_blank" rel="noreferrer">
        {source.title}
        <ArrowUpRight size={11} aria-hidden="true" />
      </a>{" "}
      · {source.publisher} · {source.licence_id} · {factSourceCaption(source)}
    </p>
  );
}

function Description({ text: raw }: { text?: string }) {
  if (!raw) return null;
  // PTAC publishes some descriptions in lower case.
  const text = raw.charAt(0).toLocaleUpperCase("lv") + raw.slice(1);
  if (text.length <= 220) return <p className={styles.text}>{text}</p>;
  return (
    <details className={styles.more}>
      <summary>
        <span className={`${styles.text} ${styles.closed}`}>
          {text.slice(0, 200).trimEnd()}…{" "}
        </span>
        <span className={`${styles.toggle} ${styles.closed}`}>
          Rādīt pilnu tekstu
        </span>
        <span className={`${styles.toggle} ${styles.opened}`}>
          Paslēpt tekstu
        </span>
      </summary>
      <p className={styles.text}>{text}</p>
    </details>
  );
}

function Counterpart({ item }: { item: RegisterFact }) {
  const { counterpart_name: name, counterpart_number: id } = item.details;
  if (!name) return null;
  return (
    <>
      {" · "}
      {item.details.counterpart_role}:{" "}
      {id ? <Link href={`/company/${id}`}>{name}</Link> : name}
    </>
  );
}

function Complaint({ item }: { item: RegisterFact }) {
  const decisions = item.details.decisions || [];
  return (
    <li>
      <p className={styles.line}>
        <time dateTime={item.event_on || undefined}>{date(item.event_on)}</time>{" "}
        · <strong>{complaintRole(item)}</strong>
        <Counterpart item={item} />
      </p>
      <p className={styles.text}>
        {item.title}
        {item.details.procurement_id && (
          <span className={styles.muted}> · {item.details.procurement_id}</span>
        )}
      </p>
      <p className={styles.meta}>
        {[item.details.type, item.status_label].filter(Boolean).join(" · ")}
        {decisions.map((d, index) => (
          <span key={index}>
            {" · "}
            {d.url ? (
              <a href={d.url} target="_blank" rel="noreferrer">
                {d.type}
              </a>
            ) : (
              d.type
            )}
            {d.date ? ` ${date(d.date)}` : ""}
          </span>
        ))}
      </p>
    </li>
  );
}

function PublicBenefit({ item }: { item: RegisterFact }) {
  const areas = item.details.areas || [];
  const decisions = item.details.decisions || [];
  return (
    <li>
      <p className={styles.line}>
        <strong>{statusLine(item)}</strong>
        {item.title && <span className={styles.muted}> · {item.title}</span>}
      </p>
      {areas.length > 0 && (
        <p className={styles.text}>
          Darbības jomas: {areas.map((a) => a.name).join("; ")}
        </p>
      )}
      {decisions.length > 0 && (
        <p className={styles.meta}>
          VID lēmumi:{" "}
          {decisions
            .map((d) =>
              [date(d.effective_on || d.decided_on), d.decision]
                .filter(Boolean)
                .join(" "),
            )
            .join(" · ")}
        </p>
      )}
    </li>
  );
}

function Fact({ item }: { item: RegisterFact }) {
  if (item.family === "complaints") return <Complaint item={item} />;
  if (item.family === "public_benefit") return <PublicBenefit item={item} />;
  if (item.family === "interest_representatives")
    return (
      <li>
        <p className={styles.line}>
          Sarakstā kopš {date(item.start_on)}
          {item.details.updated_on && (
            <span className={styles.muted}>
              {" "}
              · ieraksts mainīts {date(item.details.updated_on)}
            </span>
          )}
        </p>
      </li>
    );
  if (item.family === "min_wage")
    return (
      <li>
        <p className={styles.line}>
          Periods {factPeriod(item.start_on, item.end_on)}
          <span className={styles.muted}>
            {" "}
            ·{" "}
            {item.in_latest
              ? "pēdējā publicētajā VID sarakstā"
              : "iepriekšējā VID sarakstā"}
          </span>
        </p>
      </li>
    );
  return (
    <li>
      <p className={styles.line}>{factLine(item)}</p>
      {item.family === "commitments" && item.title && (
        <p className={styles.text}>{item.title}</p>
      )}
      <Description text={item.details.description} />
    </li>
  );
}

/** Official decisions, lists, complaints and statuses held under this number. */
export default function CompanyRecords({ company }: { company: string }) {
  const [data, setData] = useState<Result | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    setBusy(true);
    setError("");
    fetch(`/api/v1/companies/${company}/records`, { signal: abort.signal })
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

  const sources = new Map((data?.sources || []).map((s) => [s.key, s]));
  const groups = order
    .map((family) => ({
      family,
      items: (data?.items || []).filter((item) => item.family === family),
    }))
    .filter((group) => group.items.length);
  const total = data?.items.length || 0;
  return (
    <section
      className={styles.records}
      aria-labelledby="records-title"
      aria-busy={busy}
    >
      <div className="section-title">
        <h2 id="records-title">Lēmumi un statusi</h2>
        {data?.available && (
          <span>
            {number(total)} {plural(total, "ieraksts", "ieraksti")}
          </span>
        )}
      </div>
      {busy && !data && (
        <p role="status" className="empty-inline">
          Ielādējam datus…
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
        <p className="empty-inline">Šie dati vēl nav importēti.</p>
      )}
      {data?.available && (
        <>
          <p className={styles.intro}>
            VID, PTAC, Iepirkumu uzraudzības biroja un Uzņēmumu reģistra atvērto
            datu ieraksti ar šī uzņēmuma reģistrācijas numuru. Ieraksts nozīmē
            tikai to, ka iestāde to publicējusi.
          </p>
          {groups.length ? (
            groups.map(({ family, items }) => {
              const source = sources.get(items[0].source);
              return (
                <article key={family} className={styles.group}>
                  <h3>
                    {familyTitles[family]}
                    {items.length > 1 && (
                      <span className={styles.count}>
                        {" "}
                        · {number(items.length)}
                      </span>
                    )}
                  </h3>
                  <ul className={styles.items}>
                    {items.map((item) => (
                      <Fact key={item.id} item={item} />
                    ))}
                  </ul>
                  <SourceLine source={source} />
                </article>
              );
            })
          ) : (
            <p className="empty-inline">
              Importētajos sarakstos ar šo reģistrācijas numuru ierakstu nav.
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
                  {factSourceCaption(source)}
                </li>
              ))}
            </ul>
          </details>
        </>
      )}
    </section>
  );
}
