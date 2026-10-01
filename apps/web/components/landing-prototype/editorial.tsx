import Link from "next/link";
import type { LandingDesignProps } from "./types";
import styles from "./editorial.module.css";

export default function Editorial({
  header,
  search,
  map,
  footer,
  mapHref,
  hasQuery,
}: LandingDesignProps) {
  return (
    <div className={styles.editorial} data-has-query={hasQuery || undefined}>
      {header}

      <main className={styles.main} id="main">
        <div className={styles.introduction}>
          <h1>
            Latvija <span>tuvplānā.</span>
          </h1>
          <p>Uzņēmumi, īpašumi un publiskā nauda — pārbaudāmos datos.</p>
        </div>

        <div className={styles.search}>{search}</div>

        <section className={styles.territory} aria-label="Izpēti Latviju kartē">
          <div className={styles.mapViewport}>{map}</div>
          <div className={styles.mapDescription}>
            <p>Zeme, ēkas un to apkārtne.</p>
            <Link className={styles.mapLink} href={mapHref} prefetch={false}>
              Atvērt karti
              <svg
                viewBox="0 0 24 24"
                width="20"
                height="20"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
              >
                <path d="M5 12h14M13 6l6 6-6 6" />
              </svg>
            </Link>
          </div>
        </section>
      </main>

      <div className={styles.footer}>{footer}</div>
    </div>
  );
}
