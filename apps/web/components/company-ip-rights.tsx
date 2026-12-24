"use client";

import { useEffect, useState } from "react";
import { number } from "@shared/lib/format";
import {
  classLabel,
  groupCounts,
  groupLabel,
  rightDates,
  rightNumber,
  rightsNoun,
  rightTitle,
  type CompanyIpRights as Result,
  type IpGroup,
  type IpRight,
} from "@shared/lib/ip-rights";
import {
  AboutData,
  Chip,
  Empty,
  Fold,
  More,
  Status,
  TabTitle,
  tab,
} from "@design/company-tab-ui";
import styles from "./company-ip-rights.module.css";

const failure = "Preču zīmju datus neizdevās ielādēt.";
const pageSize = 12;
const groups: IpGroup[] = ["active", "pending", "ended"];
const toneOf = { active: "ok", pending: "warn", ended: "quiet" } as const;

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
      className="company-ip-rights"
      aria-labelledby="ip-rights-title"
      aria-busy={busy}
    >
      <TabTitle id="ip-rights-title">Preču zīmes</TabTitle>
      {busy && !data && <Status loading="Ielādējam preču zīmju datus…" />}
      {error && (
        <Status error={error} onRetry={() => setAttempt((n) => n + 1)} />
      )}
      {data && !data.available && (
        <Empty>Preču zīmju dati vēl nav importēti.</Empty>
      )}
      {data?.available && totals && (
        <>
          {totals.total > 0 && (
            <div className={tab.filters} role="group" aria-label="Statuss">
              <button aria-pressed={group === ""} onClick={() => choose("")}>
                Visas <span>{number(totals.total)}</span>
              </button>
              {groups.map(
                (g) =>
                  totals[g] > 0 && (
                    <button
                      key={g}
                      aria-pressed={group === g}
                      onClick={() => choose(g)}
                    >
                      {groupLabel[g]} <span>{number(totals[g])}</span>
                    </button>
                  ),
              )}
            </div>
          )}
          {items.length > 0 ? (
            <ul className={tab.list}>
              {items.map((item) => (
                <Right key={item.id} item={item} />
              ))}
            </ul>
          ) : (
            !busy && <Empty>Nav preču zīmju.</Empty>
          )}
          <More
            left={data.total - items.length}
            busy={busy}
            onClick={() => setOffset(items.length)}
          />
          <AboutData>
            {data.notes.map((note) => (
              <p key={note}>{note}</p>
            ))}
            <ul>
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
          </AboutData>
        </>
      )}
    </section>
  );
}

function Right({ item }: { item: IpRight }) {
  const [registered, until] = rightDates(item).split(" · ");
  const kind = item.kind === "design" ? "Lokarno klases" : "Nīcas klases";
  return (
    <li className={tab.row} data-group={item.status_group}>
      <div className={tab.main}>
        <p
          className={`${tab.title} ${
            item.status_group === "ended" ? tab.muted : ""
          }`}
        >
          {rightTitle(item)}
        </p>
        <div className={`${tab.sub} ${styles.line}`}>
          <span>
            {[rightNumber(item), registered].filter(Boolean).join(" · ")}
          </span>
          {item.classes.length > 0 && (
            <span className={styles.classes}>
              <span className="sr-only">{kind}: </span>
              {item.classes.map((c) => (
                <span key={c.number} title={classLabel(c)}>
                  {c.number}
                </span>
              ))}
            </span>
          )}
          {item.classes.some((c) => c.label) && (
            <Fold
              inline
              label="Klases"
              facts={item.classes.map((c) => [String(c.number), c.label])}
            />
          )}
        </div>
        {item.owner.match_method === "former_name" && (
          <p className={tab.sub}>
            Reģistrā norādīts agrākais nosaukums: {item.owner.name}
          </p>
        )}
      </div>
      <div className={tab.end}>
        <Chip tone={toneOf[item.status_group]}>
          <span className="sr-only">Statuss: </span>
          {item.status_label}
        </Chip>
        {until && <small>{until}</small>}
      </div>
    </li>
  );
}
