"use client";

import { ArrowUpRight } from "lucide-react";
import { date, number } from "@shared/lib/format";
import type { IndicatorPage } from "@shared/lib/public-money";
import ScrollResults from "./scroll-results";
import styles from "./public-money.module.css";
import { useGrowingList } from "@shared/components/use-growing-list";

export default function ProjectIndicators({ project }: { project: string }) {
  const { data, loading, error, loadMore, hasMore, capped } = useGrowingList({
    url: `/api/v1/funding/${project}/indicators`,
    listOf: (page: IndicatorPage) => page,
    withList: (page, list) => ({ ...page, ...list }),
    itemKey: "id",
    messages: {
      load: "Projekta rādītājus neizdevās ielādēt.",
      loadEmpty: "Projekta rādītāju ieraksti nav pieejami.",
      loadMore: "Nākamos projekta rādītājus neizdevās ielādēt.",
      loadMoreEmpty: "Nākamie rādītāju ieraksti nav pieejami.",
    },
  });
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
        hasMore={hasMore}
        loading={loading}
        error={error}
        onLoadMore={loadMore}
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
      {capped && (
        <p className={styles.inline}>
          Pārējie rādītāji pieejami CFLA datu avotā.
        </p>
      )}
    </section>
  );
}
