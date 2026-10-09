"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowRight, ChevronRight, Menu, X } from "lucide-react";
import {
  clearRecentCompanies,
  useRecentCompanies,
} from "../use-recent-companies";
import { useSavedLists } from "../use-saved-lists";
import type { RecentCompany } from "@/lib/recent-companies";
import { RecentBody, ResultsBody, SearchField } from "./search-panel";
import { Segmented, useReveal } from "./segmented";
import { useLandingSearch } from "./use-landing-search";
import "./landing.css";
import styles from "./landing.module.css";

const MAP_HREF = "/map";
/** Matches the results card's max height in landing.module.css. */
const RESULTS_MAX_HEIGHT = 460;

/** Homepage: warm white canvas, one search field and the main sections. */
export default function Landing() {
  const root = useRef<HTMLDivElement>(null);
  const [menu, setMenu] = useState(false);
  const search = useLandingSearch();
  const typing = !!search.trimmed;
  const { mounted, shown } = useReveal(typing);
  const recent = useRecentCompanies();
  const recentItems = recent?.items ?? [];
  const savedLists = useSavedLists()?.lists.length ?? 0;
  // One card under the search: recently viewed companies while the field is
  // empty, results while typing. Its content swaps in place.
  const recentShown = !typing && recentItems.length > 0;
  // Clearing the history collapses the card; keep its last rows while it does.
  const recentReveal = useReveal(recentShown);
  const lastRecent = useRef<RecentCompany[]>([]);
  if (recentItems.length) lastRecent.current = recentItems;
  const view = !typing && recentReveal.mounted ? "recent" : "results";
  const [announcement, setAnnouncement] = useState("");
  // Typing from the recent card keeps the field where it is; only an empty
  // homepage lifts the search toward the top.
  const [anchored, setAnchored] = useState(false);
  const recentWasShown = useRef(false);
  useEffect(() => {
    if (!typing) setAnchored(false);
    else if (recentWasShown.current) setAnchored(true);
    if (typing) setAnnouncement("");
  }, [typing]);
  useEffect(() => {
    recentWasShown.current = recentShown;
  });
  const card = useCardHeight(view, anchored);

  useEffect(() => {
    if (!menu) return;
    const outside = (event: PointerEvent) => {
      if (
        event.target instanceof Element &&
        !event.target.closest(".lp-navigation, .lp-menu-button")
      )
        setMenu(false);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setMenu(false);
      root.current
        ?.querySelector<HTMLButtonElement>(".lp-menu-button")
        ?.focus({ preventScroll: true });
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [menu]);

  return (
    <div
      ref={root}
      className="landing-design-prototype"
      data-variant="focus-white"
      data-view="landing"
    >
      <div className={`${styles.page} ap-root`}>
        <header className="lp-header">
          <Link href="/" className="lp-brand" aria-label="Salikums sākumlapa">
            <img src="/brand/salikums.svg" alt="" width={29} height={29} />
            Salikums
          </Link>
          <Link className="lp-header-map" href={MAP_HREF}>
            Karte <ArrowRight size={16} aria-hidden="true" />
          </Link>
          <button
            className="lp-menu-button"
            aria-label={menu ? "Aizvērt izvēlni" : "Atvērt izvēlni"}
            aria-expanded={menu}
            aria-controls="lp-navigation"
            onClick={() => setMenu(!menu)}
          >
            {menu ? <X size={19} /> : <Menu size={19} />}
            <span>Izvēlne</span>
          </button>
          <nav
            id="lp-navigation"
            className="lp-navigation"
            data-open={menu}
            aria-label="Galvenā navigācija"
          >
            <Link href="/companies">Uzņēmumi</Link>
            <Link href={MAP_HREF} data-map="">
              Karte
            </Link>
            <Link href="/projects">Projekti</Link>
            <Link href="/procurement">Iepirkumi</Link>
          </nav>
        </header>
        <main
          className={styles.main}
          id="main"
          data-open={(shown && !anchored) || undefined}
          data-anchored={anchored || undefined}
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
            data-shown={
              shown ||
              recentShown ||
              // Hold the card open while typing swaps recent rows for results.
              (typing && recentReveal.mounted) ||
              undefined
            }
            data-view={view}
          >
            <div>
              {(mounted || view === "recent") && (
                <div
                  ref={card.outer}
                  className={styles.card}
                  data-view={view}
                  data-animate={card.animate || undefined}
                  style={card.style}
                >
                  <div ref={card.inner} className={styles.cardInner}>
                    {view === "recent" ? (
                      <RecentBody
                        items={lastRecent.current}
                        savedLists={savedLists}
                        onClear={() => {
                          clearRecentCompanies();
                          setAnnouncement("Skatīto uzņēmumu vēsture notīrīta.");
                          // The card collapses; keep focus in the search.
                          root.current
                            ?.querySelector<HTMLInputElement>(".fl-input")
                            ?.focus({ preventScroll: true });
                        }}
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
          {!mounted && (
            <nav className={styles.quick} aria-label="Citas sadaļas">
              <Link href={MAP_HREF}>
                <span>
                  <strong>Karte</strong>
                  <small>Zemes vienības, ēkas un plānojums</small>
                </span>
                <ChevronRight size={18} strokeWidth={2} aria-hidden="true" />
              </Link>
              <Link href="/projects">
                <span>
                  <strong>Projekti</strong>
                  <small>Projektu pārskats un iespējas uzņēmumiem</small>
                </span>
                <ChevronRight size={18} strokeWidth={2} aria-hidden="true" />
              </Link>
              <Link href="/procurement">
                <span>
                  <strong>Iepirkumi</strong>
                  <small>Līgumi, pasūtītāji, piegādātāji</small>
                </span>
                <ChevronRight size={18} strokeWidth={2} aria-hidden="true" />
              </Link>
              {/* Only this browser knows its lists, so the link appears after
                  hydration — last, so nothing above it moves. */}
              {savedLists > 0 && (
                <Link href="/saved">
                  <span>
                    <strong>Saglabātie</strong>
                    <small>Tavi uzņēmumu saraksti šajā pārlūkā</small>
                  </span>
                  <ChevronRight size={18} strokeWidth={2} aria-hidden="true" />
                </Link>
              )}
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
            </nav>
          </footer>
        </div>
      </div>
    </div>
  );
}

/**
 * The card's height follows its content in the recent view and the fixed
 * results height otherwise, and animates between the two: CSS cannot
 * transition to `auto`, so the recent content is measured.
 */
function useCardHeight(view: "recent" | "results", anchored: boolean) {
  const outer = useRef<HTMLDivElement>(null);
  const inner = useRef<HTMLDivElement>(null);
  const [height, setHeight] = useState<number | null>(null);
  // Typing from the recent card never makes the card shorter than it was.
  const recentHeight = useRef(0);
  // The first size is applied directly; later changes animate.
  const [animate, setAnimate] = useState(false);
  useLayoutEffect(() => {
    if (view !== "recent") return setHeight(null);
    const content = inner.current;
    if (!content) return;
    const measure = () => {
      recentHeight.current = content.offsetHeight;
      setHeight(content.offsetHeight);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(content);
    return () => observer.disconnect();
  }, [view]);
  useEffect(() => {
    const frame = requestAnimationFrame(() => setAnimate(true));
    return () => cancelAnimationFrame(frame);
  }, []);
  return {
    outer,
    inner,
    style:
      height != null
        ? { height }
        : anchored && recentHeight.current
          ? { minHeight: Math.min(RESULTS_MAX_HEIGHT, recentHeight.current) }
          : undefined,
    animate,
  };
}
