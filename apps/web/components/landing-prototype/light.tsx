import type { LandingDesignProps } from "./types";
import { CategoryRow, ResultsBody, SearchField } from "./landing-parts";
import { useLandingSearch } from "./use-landing-search";
import styles from "./light.module.css";

/** Fokuss Gaisma: a luminous shell, one layered object, and the real map beneath the search. */
export default function Light({
  header,
  footer,
  map,
  mapHref,
}: LandingDesignProps) {
  const s = useLandingSearch("lg");
  return (
    <div className={styles.page}>
      <div className={styles.shell}>
        {header}
        <main className={styles.main} id="main">
          <h1 className={styles.title}>Atrodi uzņēmumu, cilvēku vai vietu.</h1>
          <p className={styles.lede}>
            Uzņēmumi, cilvēki, publiskā nauda un karte vienuviet.
          </p>
          <div className={styles.stage}>
            <div className={styles.pill}>
              <SearchField s={s} />
            </div>
            <section className={styles.panel} aria-label="Meklēšana un karte">
              <CategoryRow s={s} mapHref={mapHref} className={styles.cats} />
              <div className={styles.body}>
                <div className={styles.map}>{map}</div>
                {s.trimmed && (
                  <div className={styles.results}>
                    <ResultsBody s={s} />
                  </div>
                )}
              </div>
            </section>
          </div>
        </main>
        <div className={styles.footer}>{footer}</div>
      </div>
    </div>
  );
}
