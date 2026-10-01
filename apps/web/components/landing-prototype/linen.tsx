import type { LandingDesignProps } from "./types";
import { CategoryRow, ResultsBody, SearchField } from "./landing-parts";
import { useLandingSearch } from "./use-landing-search";
import MapPreview from "./map-preview";
import styles from "./linen.module.css";

/** Lino: paper, Baltic ink and one carmine; the answer opens in the same rounded slab as the map. */
export default function Linen({ header, footer, mapHref }: LandingDesignProps) {
  const s = useLandingSearch("ln");
  return (
    <div className={styles.page}>
      {header}
      <main className={styles.main} id="main">
        <section className={styles.left}>
          <h1 className={styles.title}>
            Latvijas uzņēmumi, cilvēki un vietas <span>saliktas kopā.</span>
          </h1>
          <div className={styles.field}>
            <SearchField s={s} />
          </div>
          <CategoryRow s={s} mapHref={mapHref} className={styles.cats} />
        </section>
        <section className={styles.slab} aria-label="Karte un rezultāti">
          <div className={styles.map} aria-hidden="true">
            <MapPreview
              tone="paper"
              center={[24.1115, 56.9496]}
              zoom={13.4}
              bearing={-14}
            />
          </div>
          {s.trimmed && (
            <div className={styles.answer}>
              <ResultsBody s={s} />
            </div>
          )}
        </section>
        <div className={styles.footer}>{footer}</div>
      </main>
    </div>
  );
}
