import type { LandingDesignProps } from "./types";
import { CategoryRow, ResultsBody, SearchField } from "./landing-parts";
import { useLandingSearch } from "./use-landing-search";
import styles from "./pine.module.css";

const intros: Record<string, [string, string]> = {
  companies: ["uzņēmumu", "Finanses, cilvēki un saistības vienuviet."],
  people: ["cilvēku", "Publiski reģistrētās lomas un saistītie uzņēmumi."],
  projects: ["projektu", "Finansējums, dalībnieki un projekta norise."],
  procurement: ["līgumu", "Publiskie iepirkumi, pasūtītāji un piegādātāji."],
  addresses: ["adresi", "Vieta kartē un tajā reģistrētie uzņēmumi."],
  industries: ["nozari", "Uzņēmumi un to darbības jomas."],
};

// The Salikums mark, enlarged and cropped: brand-owned art instead of stock imagery.
const mark = "M3 3h18v5H8v13H3zm8 8h18v18H11v-5h13V16H11z";

/** Priede: a saturated pine field with the brand mark as architecture, and one white bar that drops its answer as a floating sheet. */
export default function Pine({ header, footer, mapHref }: LandingDesignProps) {
  const s = useLandingSearch("pn");
  const [noun, description] = intros[s.kind];
  return (
    <div className={styles.page}>
      <svg
        className={styles.art}
        viewBox="0 0 32 32"
        aria-hidden="true"
        focusable="false"
      >
        <path className={styles.markFill} d={mark} />
      </svg>
      <div className={styles.content}>
        {header}
        <main className={styles.main} id="main">
          <h1 className={styles.title}>
            Atrodi <span>{noun}.</span>
          </h1>
          <p className={styles.lede}>{description}</p>
          <div className={styles.stack}>
            <div className={styles.bar}>
              <SearchField s={s} />
            </div>
            <CategoryRow s={s} mapHref={mapHref} className={styles.cats} />
            {s.trimmed && (
              <div className={styles.sheet}>
                <ResultsBody s={s} />
              </div>
            )}
          </div>
        </main>
        <div className={styles.footer}>{footer}</div>
      </div>
    </div>
  );
}
