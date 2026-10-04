import Link from "next/link";
import { ChevronRight } from "lucide-react";
import type { LandingDesignProps } from "./types";
import { ResultsBody, SearchField } from "./landing-parts";
import { Segmented, useReveal } from "./apple-kit";
import { useLandingSearch } from "./use-landing-search";
import styles from "./white.module.css";

/** Balts: warm white canvas, white surfaces, one blue. Everything is layered, concentric and eased. */
export default function White({ header, footer, mapHref }: LandingDesignProps) {
  const s = useLandingSearch("wh");
  const { mounted, shown } = useReveal(!!s.trimmed);
  return (
    <div className={`${styles.page} ap-root`}>
      {header}
      <main className={styles.main} id="main" data-open={shown || undefined}>
        <h1 className={styles.title}>
          Latvijas dati. <span>Atvērti un skaidri.</span>
        </h1>
        <div className={styles.field}>
          <SearchField s={s} />
        </div>
        <div className={styles.controls}>
          <Segmented s={s} />
        </div>
        <div
          className={`${styles.reveal} ap-reveal`}
          data-shown={shown || undefined}
        >
          <div>
            {mounted && (
              <div className={styles.card}>
                <ResultsBody s={s} />
              </div>
            )}
          </div>
        </div>
        {!mounted && (
          <nav className={styles.quick} aria-label="Citas sadaļas">
            <Link href={mapHref}>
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
      </main>
      <div className={styles.footer}>{footer}</div>
    </div>
  );
}
