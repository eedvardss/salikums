import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import type { LandingDesignProps } from "./types";
import styles from "./focus.module.css";

export default function Focus({
  header,
  search,
  map,
  footer,
  mapHref,
  hasQuery,
}: LandingDesignProps) {
  return (
    <div className={styles.page} data-searching={hasQuery || undefined}>
      {header}
      <main className={styles.main} id="main">
        <section className={styles.finder} aria-labelledby="focus-title">
          <div className={styles.intro}>
            <h1 id="focus-title" className={styles.title}>
              Atrodi uzņēmumu.
              <br />
              <span>Ieraugi kopainu.</span>
            </h1>
            <p className={styles.description}>
              Uzņēmumi, cilvēki un vietas.
              <br />
              Publiskie dati, ko salikt kopā.
            </p>
          </div>
          <div className={styles.search}>{search}</div>
        </section>

        <figure className={styles.cartography}>
          <div className={styles.mapCanvas}>{map}</div>
          <figcaption className={styles.mapCaption}>
            <span>Adreses, zeme un ēkas</span>
            <Link href={mapHref} className={styles.mapLink}>
              Atvērt karti
              <ArrowUpRight size={17} strokeWidth={1.6} aria-hidden="true" />
            </Link>
          </figcaption>
        </figure>
      </main>
      <div className={styles.footer}>{footer}</div>
    </div>
  );
}
