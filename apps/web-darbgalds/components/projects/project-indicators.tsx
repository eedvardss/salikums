"use client";
import { date, number } from "@shared/lib/format";
import type { IndicatorPage } from "@shared/lib/public-money";
import ScrollResults from "../scroll-results";
import { useGrowingList } from "@shared/components/use-growing-list";
import PaneHeader from "../workbench/pane-header";
import { PaneNote } from "../workbench/pane-parts";
import table from "../workbench/table.module.css";

/** What the project promised and what it has reached, as published. */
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
    <>
      <PaneHeader level={2} title="Projekta rādītāji">
        {data?.items[0] && (
          <a
            href={data.items[0].source_url}
            target="_blank"
            rel="noreferrer"
            className="source-link"
          >
            CFLA rādītāju avots
          </a>
        )}
      </PaneHeader>
      <ScrollResults
        flow
        label="Plānotie un sasniegtie projekta rādītāji"
        hasMore={hasMore}
        loading={loading}
        error={error}
        onLoadMore={loadMore}
        resetKey={project}
      >
        <table className={table.table}>
          <thead>
            <tr>
              <th scope="col">Rādītājs</th>
              <th scope="col" className={table.number}>
                Plānots
              </th>
              <th scope="col" className={table.number}>
                Sasniegts
              </th>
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
                      item.deadline_text && `Termiņš: ${item.deadline_text}`,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </small>
                </th>
                <td className={table.number}>
                  {item.planned == null ? "—" : number(item.planned, 2)}
                </td>
                <td className={table.number}>
                  {item.achieved == null
                    ? "Nav publicēts"
                    : number(item.achieved, 2)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollResults>
      {data?.items[0] && (
        <PaneNote>
          CFLA publicētās vērtības; tās nav neatkarīgs ietekmes novērtējums.
          Kopija {date(data.items[0].snapshot_at)}
          {data.items.every((item) => !item.achieved_published)
            ? " Šis avots publicē tikai plānotās vērtības."
            : ""}
        </PaneNote>
      )}
      {capped && (
        <PaneNote>Pārējie rādītāji pieejami CFLA datu avotā.</PaneNote>
      )}
    </>
  );
}
