"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowRight, ChevronRight, Menu, X } from "lucide-react";
import { RecentCompanyList } from "../recent-companies";
import { ResultsBody, SearchField } from "./search-panel";
import { Segmented, useReveal } from "./segmented";
import { useLandingSearch } from "./use-landing-search";
import "./landing.css";
import styles from "./landing.module.css";

const MAP_HREF = "/map";

/** Homepage: warm white canvas, one search field and the main sections. */
export default function Landing() {
  const root = useRef<HTMLDivElement>(null);
  const [menu, setMenu] = useState(false);
  const search = useLandingSearch();
  const { mounted, shown } = useReveal(!!search.trimmed);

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
        <main className={styles.main} id="main" data-open={shown || undefined}>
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
            data-shown={shown || undefined}
          >
            <div>
              {mounted && (
                <div className={styles.card}>
                  <ResultsBody search={search} />
                </div>
              )}
            </div>
          </div>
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
            </nav>
          )}
          {/* After the quick links, so appearing on hydration shifts nothing above it. */}
          {!mounted && <RecentCompanyList />}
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
