import type { KeyboardEvent } from "react";
import Link from "next/link";
import { ArrowRight, Check } from "lucide-react";
import type { LandingDesignProps } from "./types";
import { CategoryRow, ResultsBody, SearchField } from "./landing-parts";
import { kindKeys, useLandingSearch } from "./use-landing-search";
import styles from "./night.module.css";

const introductions: Record<string, [string, string]> = {
  companies: ["Atrodi uzņēmumu.", "Finanses, cilvēki un saistības vienuviet."],
  people: [
    "Atrodi cilvēku.",
    "Publiski reģistrētās lomas un saistītie uzņēmumi.",
  ],
  projects: ["Atrodi projektu.", "Finansējums, dalībnieki un projekta norise."],
  procurement: [
    "Atrodi līgumu.",
    "Publiskie iepirkumi, pasūtītāji un piegādātāji.",
  ],
  addresses: ["Atrodi adresi.", "Vieta kartē un tajā reģistrētie uzņēmumi."],
  industries: ["Atrodi nozari.", "Uzņēmumi un to darbības jomas."],
};

/** Fokuss Nakts: a dark shell and a palette-style panel; arrow keys switch category while the field is empty. */
export default function Night({ header, footer, mapHref }: LandingDesignProps) {
  const s = useLandingSearch("nk");
  const [title, description] = introductions[s.kind];

  // With nothing typed, Up/Down step through the categories shown in the panel.
  const withScope = {
    ...s,
    onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
      if (
        !s.trimmed &&
        (event.key === "ArrowDown" || event.key === "ArrowUp")
      ) {
        event.preventDefault();
        const step = event.key === "ArrowDown" ? 1 : -1;
        s.setKind(
          kindKeys[
            (kindKeys.indexOf(s.kind) + step + kindKeys.length) %
              kindKeys.length
          ],
        );
        return;
      }
      s.onKeyDown(event);
    },
  };

  return (
    <div className={styles.page}>
      <div className={styles.shell}>
        {header}
        <main className={styles.main} id="main">
          <div className={styles.intro}>
            <h1 className={styles.title}>{title}</h1>
            <p className={styles.lede}>{description}</p>
          </div>
          <div className={styles.field}>
            <SearchField s={withScope} />
          </div>
          <section
            className={styles.panel}
            aria-label="Meklēšanas veids un rezultāti"
          >
            {s.trimmed ? (
              <div className={styles.found}>
                <CategoryRow s={s} className={styles.scope} />
                <div className={styles.list}>
                  <ResultsBody s={s} />
                </div>
              </div>
            ) : (
              <div className={styles.rows}>
                <div role="radiogroup" aria-label="Meklēšanas veids">
                  {kindKeys.map((key) => (
                    <button
                      key={key}
                      type="button"
                      role="radio"
                      aria-checked={s.kind === key}
                      tabIndex={s.kind === key ? 0 : -1}
                      onClick={() => {
                        s.setKind(key);
                        s.input.current?.focus();
                      }}
                      onKeyDown={(event) => {
                        const step =
                          event.key === "ArrowDown" ||
                          event.key === "ArrowRight"
                            ? 1
                            : event.key === "ArrowUp" ||
                                event.key === "ArrowLeft"
                              ? -1
                              : 0;
                        if (!step) return;
                        event.preventDefault();
                        const next =
                          kindKeys[
                            (kindKeys.indexOf(key) + step + kindKeys.length) %
                              kindKeys.length
                          ];
                        s.setKind(next);
                        (
                          event.currentTarget.parentElement?.querySelector(
                            `[data-kind="${next}"]`,
                          ) as HTMLElement | null
                        )?.focus();
                      }}
                      data-kind={key}
                    >
                      <span className={styles.rowName}>
                        {s.kinds[key].label}
                      </span>
                      <span className={styles.rowHint}>
                        {s.kinds[key].hint}
                      </span>
                      {s.kind === key && <Check size={18} aria-hidden="true" />}
                    </button>
                  ))}
                </div>
                <Link href={mapHref} className={styles.mapRow}>
                  <span className={styles.rowName}>Karte</span>
                  <span className={styles.rowHint}>
                    Zemes vienības, ēkas un plānojums
                  </span>
                  <ArrowRight size={18} aria-hidden="true" />
                </Link>
              </div>
            )}
          </section>
        </main>
        <div className={styles.footer}>{footer}</div>
      </div>
    </div>
  );
}
