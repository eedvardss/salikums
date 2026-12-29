"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import LogOut from "@shared/components/log-out";
import OtherDesignLink from "@shared/components/other-design-link";
import { ChevronRight } from "lucide-react";
import {
  clearRecentCompanies,
  useRecentCompanies,
} from "@shared/components/use-recent-companies";
import LandingHeader from "./landing-header";
import { RecentBody } from "./recent-body";
import { ResultsBody } from "./results-body";
import { SearchField } from "./search-field";
import { Segmented } from "./segmented";
import { useLandingSearch } from "@shared/components/search/use-landing-search";
import { useResultsCard } from "./use-results-card";
import "./landing.css";
import styles from "./landing.module.css";

/** Homepage: warm white canvas, one search field and the main sections. */
export default function Landing() {
  const search = useLandingSearch();
  const typing = !!search.trimmed;
  const recent = useRecentCompanies();
  const card = useResultsCard(typing, recent?.items ?? []);
  const [announcement, setAnnouncement] = useState("");
  useEffect(() => {
    if (typing) setAnnouncement("");
  }, [typing]);
  function clearHistory() {
    clearRecentCompanies();
    setAnnouncement("Skatīto uzņēmumu vēsture notīrīta.");
    // The card collapses; keep focus in the search.
    search.input.current?.focus({ preventScroll: true });
  }

  return (
    <div
      className="landing-design-prototype"
      data-variant="focus-white"
      data-view="landing"
    >
      <div className={`${styles.page} ap-root`}>
        <LandingHeader />
        <main
          className={styles.main}
          id="main"
          data-open={card.lifted || undefined}
          data-anchored={card.anchored || undefined}
        >
          <h1 className={styles.title}>
            Latvijas dati. <span>Atvērti un skaidri.</span>
          </h1>
          <div className={styles.field}>
            <SearchField search={search} />
          </div>
          <div className={styles.controls}>
            <Segmented search={search} />
          </div>
          <div
            className={`${styles.reveal} ap-reveal`}
            data-shown={card.shown || undefined}
            data-view={card.view}
          >
            <div>
              {card.mounted && (
                <div
                  className={styles.card}
                  data-view={card.view}
                  data-animate={card.animate || undefined}
                  style={card.style}
                >
                  <div ref={card.inner} className={styles.cardInner}>
                    {card.view === "recent" ? (
                      <RecentBody
                        items={card.recentRows}
                        onClear={clearHistory}
                      />
                    ) : (
                      <ResultsBody search={search} />
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
          <p className="sr-only" role="status">
            {announcement}
          </p>
          {!card.resultsMounted && (
            <nav className={styles.quick} aria-label="Citas sadaļas">
              <SectionLink
                href="/map"
                title="Karte"
                description="Zemes vienības, ēkas un plānojums"
              />
              <SectionLink
                href="/projects"
                title="Projekti"
                description="Projektu pārskats un iespējas uzņēmumiem"
              />
              <SectionLink
                href="/procurement"
                title="Iepirkumi"
                description="Līgumi, pasūtītāji, piegādātāji"
              />
            </nav>
          )}
        </main>
        <div className={styles.footer}>
          <footer className="lp-footer">
            <span>Salikums</span>
            <nav aria-label="Vietnes informācija">
              <Link href="/sources">Datu avoti</Link>
              <Link href="/privacy">Privātums</Link>
              <Link href="/terms">Noteikumi</Link>
              <Link href="/data-corrections">Labot datus</Link>
              <OtherDesignLink>Darbgalda dizains</OtherDesignLink>
              <LogOut />
            </nav>
          </footer>
        </div>
      </div>
    </div>
  );
}

function SectionLink({
  href,
  title,
  description,
}: {
  href: string;
  title: string;
  description: string;
}) {
  return (
    <Link href={href}>
      <span>
        <strong>{title}</strong>
        <small>{description}</small>
      </span>
      <ChevronRight size={18} strokeWidth={2} aria-hidden="true" />
    </Link>
  );
}
