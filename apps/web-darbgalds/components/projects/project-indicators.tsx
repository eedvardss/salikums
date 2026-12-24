"use client";
import ScrollResults from "@shared/components/scroll-results";
import IndicatorTable from "@shared/components/projects/indicator-table";
import { useProjectIndicators } from "@shared/components/projects/use-project-indicators";
import PaneHeader from "../workbench/pane-header";
import { PaneNote } from "../workbench/pane-parts";

/** What the project promised and what it has reached, as published. */
export default function ProjectIndicators({ project }: { project: string }) {
  const { items, none, sourceUrl, note, capped, ...list } =
    useProjectIndicators(project);
  if (none) return null;
  return (
    <>
      <PaneHeader level={2} title="Projekta rādītāji">
        {sourceUrl && (
          <a
            href={sourceUrl}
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
        hasMore={list.hasMore}
        loading={list.loading}
        error={list.error}
        onLoadMore={list.loadMore}
        resetKey={project}
      >
        <IndicatorTable items={items} />
      </ScrollResults>
      {note && <PaneNote>{note}</PaneNote>}
      {capped && (
        <PaneNote>Pārējie rādītāji pieejami CFLA datu avotā.</PaneNote>
      )}
    </>
  );
}
