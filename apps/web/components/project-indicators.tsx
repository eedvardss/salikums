"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { date, number } from "@/lib/format";
import type { IndicatorPage } from "@/lib/public-money";
import ScrollResults from "./scroll-results";
import styles from "./public-money.module.css";

export default function ProjectIndicators({ project }: { project: string }) {
  const [data, setData] = useState<IndicatorPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const request = useRef<AbortController | null>(null);
  const nextOffset = useRef(0);
  useEffect(() => {
    const controller = new AbortController();
    request.current?.abort();
    request.current = controller;
    nextOffset.current = 0;
    setData(null);
    setLoading(true);
    setError("");
    fetch(`/api/v1/funding/${project}/indicators`, {
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) throw Error("Projekta rādītājus neizdevās ielādēt.");
        return response.json() as Promise<IndicatorPage>;
      })
      .then((result) => {
        if (controller.signal.aborted) return;
        if (!result.items.length && result.total)
          throw Error("Projekta rādītāju ieraksti nav pieejami.");
        nextOffset.current = result.items.length;
        setData(result);
      })
      .catch((reason) => {
        if (!controller.signal.aborted) setError(reason.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          request.current = null;
          setLoading(false);
        }
      });
    return () => {
      controller.abort();
      request.current?.abort();
    };
  }, [project, retry]);
  async function more() {
    if (!data) {
      setRetry((value) => value + 1);
      return;
    }
    const offset = nextOffset.current;
    if (request.current || offset >= data.total || offset > 10000) return;
    const controller = new AbortController();
    request.current = controller;
    setLoading(true);
    setError("");
    try {
      const response = await fetch(
        `/api/v1/funding/${project}/indicators?offset=${offset}`,
        { signal: controller.signal },
      );
      if (!response.ok)
        throw Error("Nākamos projekta rādītājus neizdevās ielādēt.");
      const next: IndicatorPage = await response.json();
      if (controller.signal.aborted) return;
      if (!next.items.length && next.total > offset)
        throw Error("Nākamie rādītāju ieraksti nav pieejami.");
      nextOffset.current = offset + next.items.length;
      setData((previous) =>
        previous
          ? {
              ...next,
              items: [
                ...previous.items,
                ...next.items.filter(
                  (item) =>
                    !previous.items.some((existing) => existing.id === item.id),
                ),
              ],
            }
          : next,
      );
    } catch (reason) {
      if (!controller.signal.aborted)
        setError(
          reason instanceof Error
            ? reason.message
            : "Neizdevās ielādēt ierakstus.",
        );
    } finally {
      if (request.current === controller) {
        request.current = null;
        setLoading(false);
      }
    }
  }
  if (!loading && !error && (!data?.available || !data.total)) return null;
  return (
    <section
      className={styles.indicators}
      aria-labelledby="project-indicators-title"
    >
      <div className={styles.heading}>
        <h2 id="project-indicators-title">Projekta rādītāji</h2>
        {data?.items[0] && (
          <a href={data.items[0].source_url} target="_blank" rel="noreferrer">
            CFLA rādītāju avots <ArrowUpRight size={12} />
          </a>
        )}
      </div>
      <ScrollResults
        label="Plānotie un sasniegtie projekta rādītāji"
        hasMore={
          !!data &&
          nextOffset.current < data.total &&
          nextOffset.current <= 10000
        }
        loading={loading}
        error={error}
        onLoadMore={more}
        resetKey={project}
        className={styles.indicatorScroll}
      >
        <table className={styles.indicatorTable}>
          <thead>
            <tr>
              <th>Rādītājs</th>
              <th>Plānots</th>
              <th>Sasniegts</th>
            </tr>
          </thead>
          <tbody>
            {data?.items.map((item) => (
              <tr key={item.id}>
                <th scope="row">
                  {item.label}
                  <small>
                    {[
                      item.kind,
                      item.category,
                      item.unit,
                      item.deadline_text
                        ? `Termiņš: ${item.deadline_text}`
                        : null,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </small>
                </th>
                <td>{item.planned == null ? "—" : number(item.planned, 2)}</td>
                <td>
                  {item.achieved == null ? (
                    <span className={styles.unknown}>Nav publicēts</span>
                  ) : (
                    number(item.achieved, 2)
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollResults>
      {data?.items[0] && (
        <p className={styles.indicatorCaption}>
          CFLA publicētās vērtības; tās nav neatkarīgs ietekmes novērtējums.
          Kopija {date(data.items[0].snapshot_at)}
          {data.items.every((item) => !item.achieved_published)
            ? " Šis avots publicē tikai plānotās vērtības."
            : ""}
        </p>
      )}
      {data &&
        nextOffset.current > 10000 &&
        nextOffset.current < data.total && (
          <p className={styles.inline}>
            Pārējie rādītāji pieejami CFLA datu avotā.
          </p>
        )}
    </section>
  );
}
