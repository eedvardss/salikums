"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { date } from "@shared/lib/format";
import { detail, type PersonSanctions as Result } from "@shared/lib/sanctions";
import styles from "@design/person-profile/person-sanctions.module.css";

/**
 * Only records in which the Enterprise Register itself links this person's
 * role to a sanctions list. Name-only list matches are never shown on a
 * person page, and nothing renders when there are no such records.
 */
export default function PersonSanctions({ reference }: { reference: string }) {
  const [data, setData] = useState<Result | null>(null);
  useEffect(() => {
    const abort = new AbortController();
    fetch(`/api/v1/people/${encodeURIComponent(reference)}/sanctions`, {
      signal: abort.signal,
    })
      .then((response) => (response.ok ? response.json() : null))
      .then((result) => {
        if (!abort.signal.aborted) setData(result);
      })
      .catch(() => undefined);
    return () => abort.abort();
  }, [reference]);
  if (!data?.available || !data.items.length) return null;
  return (
    <section
      className={styles.sanctions}
      aria-labelledby="person-sanctions-heading"
    >
      <h2 id="person-sanctions-heading">Sankciju ieraksti UR datos</h2>
      <ul className={styles.list}>
        {data.items.map(({ entry }) => {
          const company = detail(entry, "related_registration_number");
          const name = detail(entry, "related_name") || company;
          const position = detail(entry, "position");
          return (
            <li key={entry.id}>
              {company ? (
                <Link href={`/company/${company}?section=sanctions`}>
                  {name}
                </Link>
              ) : (
                name
              )}
              {position && <> · {position}</>}
              <span className={styles.meta}>
                {[
                  detail(entry, "list"),
                  entry.regimes.join(", "),
                  entry.listed_on ? `iekļauts ${date(entry.listed_on)}` : "",
                ]
                  .filter(Boolean)
                  .join(" · ")}
                {entry.url && (
                  <>
                    {" · "}
                    <a href={entry.url} target="_blank" rel="noreferrer">
                      tiesiskais pamats
                      <ArrowUpRight size={11} aria-hidden="true" />
                    </a>
                  </>
                )}
              </span>
            </li>
          );
        })}
      </ul>
      {data.notes.map((note) => (
        <p key={note} className={styles.note}>
          {note}
        </p>
      ))}
    </section>
  );
}
