import { ArrowUpRight } from "lucide-react";
import type { LandingDesignProps } from "./types";
import styles from "./territory.module.css";

/** A geographic starting point with the existing company search close at hand. */
export default function Territory({
  header,
  search,
  map,
  footer,
  mapHref,
  hasQuery,
}: LandingDesignProps) {
  return (
    <div className={styles.shell}>
      <div className={styles.header}>{header}</div>
      <main id="main" className={styles.stage}>
        <div className={styles.mapCanvas}>{map}</div>

        <section
          className={`${styles.searchSheet} ${hasQuery ? styles.withResults : ""}`}
          aria-labelledby="territory-heading"
        >
          <div className={styles.introduction}>
            <h1 id="territory-heading" className={styles.title}>
              Latvija.
              <br />
              <span>Tuvplānā.</span>
            </h1>
            <p className={styles.description}>
              Uzņēmumu dati un vietu konteksts.
            </p>
          </div>
          <div className={styles.searchContent}>{search}</div>
        </section>

        <a className={styles.mapAction} href={mapHref}>
          <span>Atvērt karti</span>
          <ArrowUpRight aria-hidden="true" size={19} strokeWidth={1.7} />
        </a>
      </main>
      <div className={styles.footer}>{footer}</div>
    </div>
  );
}
