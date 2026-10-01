import type { LandingDesignProps } from "./types";
import { CategoryRow, ResultsBody, SearchField } from "./landing-parts";
import { useLandingSearch } from "./use-landing-search";
import MapPreview from "./map-preview";
import styles from "./amber.module.css";

/** Dzintars: warm black, Baltic amber, and the real map as night-time line art behind a single bright slab. */
export default function Amber({ header, footer, mapHref }: LandingDesignProps) {
  const s = useLandingSearch("am");
  return (
    <div className={styles.page}>
      <div className={styles.backdrop} aria-hidden="true">
        <MapPreview
          tone="ember"
          center={[24.1086, 56.9503]}
          zoom={13.1}
          bearing={-18}
        />
      </div>
      <div className={styles.veil} aria-hidden="true" />
      <div className={styles.content}>
        {header}
        <main className={styles.main} id="main">
          <h1 className={styles.title}>
            Zini, ar ko <span>strādā.</span>
          </h1>
          <p className={styles.lede}>
            Latvijas uzņēmumu, cilvēku un publiskās naudas dati vienuviet.
          </p>
          <div className={styles.slab}>
            <SearchField s={s} />
          </div>
          <CategoryRow s={s} mapHref={mapHref} className={styles.cats} />
          <div className={styles.drop} data-open={s.trimmed ? "" : undefined}>
            {s.trimmed && <ResultsBody s={s} />}
          </div>
        </main>
        <div className={styles.footer}>{footer}</div>
      </div>
    </div>
  );
}
