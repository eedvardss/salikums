"use client";

import { useEffect, useState } from "react";
import { number } from "@/lib/format";
import {
  classSummary,
  countsSummary,
  groupCounts,
  groupLabel,
  rightDates,
  rightNumber,
  rightsNoun,
  rightTitle,
  type CompanyIpRights as Result,
  type IpGroup,
  type IpRight,
} from "@/lib/ip-rights";
import styles from "./company-ip-rights.module.css";

const failure = "Preču zīmju datus neizdevās ielādēt.";
const pageSize = 30;
const groups: IpGroup[] = ["active", "pending", "ended"];

/** Trademarks and designs of the Latvian Patent Office linked to this company. */
export default function CompanyIpRights({ company }: { company: string }) {
  const [group, setGroup] = useState<IpGroup | "">("");
  const [data, setData] = useState<Result | null>(null);
  const [items, setItems] = useState<IpRight[]>([]);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [offset, setOffset] = useState(0);
  const choose = (next: IpGroup | "") => {
    setGroup(next);
    setOffset(0);
  };
  useEffect(() => {
    const abort = new AbortController();
    setBusy(true);
    setError("");
    const query = new URLSearchParams({
      limit: String(pageSize),
      offset: String(offset),
    });
    if (group) query.set("status", group);
    fetch(`/api/v1/companies/${company}/trademarks?${query}`, {
      signal: abort.signal,
    })
      .then(async (response) => {
        if (!response.ok) throw new Error(failure);
        return response.json() as Promise<Result>;
      })
      .then((result) => {
        if (abort.signal.aborted) return;
        setData(result);
        setItems((current) =>
          offset ? [...current, ...result.items] : result.items,
        );
      })
      .catch(() => {
        if (!abort.signal.aborted) setError(failure);
      })
      .finally(() => {
        if (!abort.signal.aborted) setBusy(false);
      });
    return () => abort.abort();
  }, [company, group, offset, attempt]);

  const totals = data ? groupCounts(data.counts) : null;
  return (
    <section
      className={styles.rights}
      aria-labelledby="ip-rights-title"
      aria-busy={busy}
    >
      <div className="section-title">
        <h2 id="ip-rights-title">Preču zīmes un dizainparaugi</h2>
        {totals && totals.total > 0 && (
          <span>{countsSummary(data!.counts)}</span>
        )}
      </div>
      {busy && !data && (
        <p role="status" className="empty-inline">
          Ielādējam preču zīmju datus…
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
        <p className="empty-inline">Preču zīmju dati vēl nav importēti.</p>
      )}
      {data?.available && totals && (
        <>
          {totals.total > 0 && (
            <div className={styles.filters} role="group" aria-label="Statuss">
              <button aria-pressed={group === ""} onClick={() => choose("")}>
                Visas {number(totals.total)}
              </button>
              {groups.map(
                (g) =>
                  totals[g] > 0 && (
                    <button
                      key={g}
                      aria-pressed={group === g}
                      onClick={() => choose(g)}
                    >
                      {groupLabel[g]} {number(totals[g])}
                    </button>
                  ),
              )}
            </div>
          )}
          {items.length ? (
            <ul className={styles.list}>
              {items.map((item) => (
                <Right key={item.id} item={item} />
              ))}
            </ul>
          ) : (
            !busy && (
              <p className="empty-inline">
                Importētajos Patentu valdes reģistros šim uzņēmumam sasaistītu
                preču zīmju vai dizainparaugu nav.
              </p>
            )
          )}
          {items.length < data.total && (
            <button
              className="text-action"
              disabled={busy}
              onClick={() => setOffset(items.length)}
            >
              Rādīt vēl ({number(data.total - items.length)})
            </button>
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
                  {number(source.row_count)} {rightsNoun(source.row_count)}{" "}
                  uzņēmumiem Latvijā
                </li>
              ))}
            </ul>
          </details>
        </>
      )}
    </section>
  );
}

function Right({ item }: { item: IpRight }) {
  const { shown, more } = classSummary(item.classes);
  const dates = rightDates(item);
  return (
    <li className={styles.item} data-group={item.status_group}>
      <div className={styles.main}>
        <p className={styles.title}>{rightTitle(item)}</p>
        <p className={styles.meta}>{rightNumber(item)}</p>
        {item.owner.match_method === "former_name" && (
          <p className={styles.meta}>
            Reģistrā norādīts agrākais nosaukums: {item.owner.name}
          </p>
        )}
      </div>
      {item.classes.length > 0 && (
        <p className={styles.classes}>
          <span className="sr-only">
            {item.kind === "design" ? "Lokarno klases: " : "Nīcas klases: "}
          </span>
          {shown.map((label) => (
            <span key={label}>{label}</span>
          ))}
          {more.length > 0 && (
            <span title={more.join("\n")}>+{more.length}</span>
          )}
        </p>
      )}
      <p className={styles.status} data-group={item.status_group}>
        <span className="sr-only">Statuss: </span>
        {item.status_label}
        {dates && <span className={styles.when}>{dates}</span>}
      </p>
    </li>
  );
}
