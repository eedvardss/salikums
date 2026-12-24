"use client";

import { ArrowUpRight } from "lucide-react";
import ScrollResults from "@shared/components/scroll-results";
import styles from "./public-money.module.css";
import IndicatorTable from "@shared/components/projects/indicator-table";
import { useProjectIndicators } from "@shared/components/projects/use-project-indicators";

/** What the project promised and what it has reached, as published. */
export default function ProjectIndicators({ project }: { project: string }) {
  const { items, none, sourceUrl, note, capped, ...list } =
    useProjectIndicators(project);
  if (none) return null;
  return (
    <section
      className={styles.indicators}
      aria-labelledby="project-indicators-title"
    >
      <div className={styles.heading}>
        <h2 id="project-indicators-title">Projekta rādītāji</h2>
        {sourceUrl && (
          <a href={sourceUrl} target="_blank" rel="noreferrer">
            CFLA rādītāju avots <ArrowUpRight size={12} />
          </a>
        )}
      </div>
      <ScrollResults
        label="Plānotie un sasniegtie projekta rādītāji"
        hasMore={list.hasMore}
        loading={list.loading}
        error={list.error}
        onLoadMore={list.loadMore}
        resetKey={project}
        className={styles.indicatorScroll}
      >
        <IndicatorTable items={items} />
      </ScrollResults>
      {note && <p className={styles.indicatorCaption}>{note}</p>}
      {capped && (
        <p className={styles.inline}>
          Pārējie rādītāji pieejami CFLA datu avotā.
        </p>
      )}
    </section>
  );
}
