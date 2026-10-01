import Link from "next/link";
import { ChevronRight } from "lucide-react";
import type { LandingDesignProps } from "./types";
import { ResultsBody, SearchField } from "./landing-parts";
import { Segmented, useReveal } from "./apple-kit";
import { useLandingSearch } from "./use-landing-search";
import MapPreview from "./map-preview";
import styles from "./glass.module.css";

/** Stikls: the map is the page; one floating glass panel holds search and grows only when there is an answer. */
export default function Glass({ header, footer, mapHref }: LandingDesignProps) {
  const s = useLandingSearch("gl");
  const { mounted, shown } = useReveal(!!s.trimmed);
  return (
    <div className={`${styles.page} ap-root`}>
      <div className={styles.map} aria-hidden="true">
        <MapPreview
          tone="maps"
          center={[24.1052, 56.9496]}
          zoom={13.6}
          bearing={0}
        />
      </div>
      <div className={styles.chrome}>{header}</div>
      <main className={styles.main} id="main">
        <section className={styles.panel} aria-label="Meklēšana">
          <h1 className={styles.title}>Meklēt Latvijā</h1>
          <SearchField s={s} />
          <div className={styles.controls}>
            <Segmented s={s} />
          </div>
          <div
            className={`${styles.reveal} ap-reveal`}
            data-shown={shown || undefined}
          >
            <div>
              {mounted && (
                <div className={styles.results}>
                  <ResultsBody s={s} />
                </div>
              )}
            </div>
          </div>
          <Link href={mapHref} className={styles.open}>
            Atvērt karti{" "}
            <ChevronRight size={16} strokeWidth={2.2} aria-hidden="true" />
          </Link>
        </section>
      </main>
      <div className={styles.footer}>{footer}</div>
    </div>
  );
}
