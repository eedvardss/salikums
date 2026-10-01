import { useRef } from "react";
import type { KeyboardEvent } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import type { LandingDesignProps } from "./types";
import { CategoryRow, ResultsBody, SearchField } from "./landing-parts";
import { kindKeys, useLandingSearch } from "./use-landing-search";
import styles from "./register.module.css";

/** Fokuss Reģistrs: the input is the headline; the category index is the navigation. */
export default function Register({
  header,
  footer,
  mapHref,
}: LandingDesignProps) {
  const s = useLandingSearch("rg");
  const index = useRef<HTMLDivElement>(null);

  // Radio-group keys: arrows move the selection and focus together.
  function moveKind(event: KeyboardEvent<HTMLDivElement>) {
    const steps: Record<string, number> = {
      ArrowRight: 1,
      ArrowDown: 1,
      ArrowLeft: -1,
      ArrowUp: -1,
    };
    if (!(event.key in steps)) return;
    event.preventDefault();
    const next =
      kindKeys[
        (kindKeys.indexOf(s.kind) + steps[event.key] + kindKeys.length) %
          kindKeys.length
      ];
    s.setKind(next);
    index.current
      ?.querySelector<HTMLButtonElement>(`[data-kind="${next}"]`)
      ?.focus();
  }

  return (
    <div className={styles.page}>
      {header}
      <main className={styles.main} id="main">
        <div className={styles.field}>
          <SearchField s={s} icon={false} asQuestion />
        </div>
        <p className={styles.hint}>
          {s.kinds[s.kind].placeholder} · {s.kinds[s.kind].hint.toLowerCase()}
        </p>
        <div className={styles.below}>
          {s.trimmed ? (
            <div className={styles.found}>
              <CategoryRow s={s} className={styles.scope} />
              <div className={styles.list}>
                <ResultsBody s={s} />
              </div>
            </div>
          ) : (
            <div className={styles.index}>
              <div
                ref={index}
                role="radiogroup"
                aria-label="Meklēšanas veids"
                className={styles.grid}
                onKeyDown={moveKind}
              >
                {kindKeys.map((key) => (
                  <button
                    key={key}
                    type="button"
                    role="radio"
                    aria-checked={s.kind === key}
                    tabIndex={s.kind === key ? 0 : -1}
                    data-kind={key}
                    onClick={() => {
                      s.setKind(key);
                      s.input.current?.focus();
                    }}
                  >
                    <span>{s.kinds[key].label}</span>
                    <small>{s.kinds[key].hint}</small>
                  </button>
                ))}
              </div>
              <Link href={mapHref} className={styles.map}>
                <span>
                  Karte <small>Zemes vienības, ēkas un plānojums</small>
                </span>
                <ArrowRight size={22} aria-hidden="true" />
              </Link>
            </div>
          )}
        </div>
      </main>
      <div className={styles.footer}>{footer}</div>
    </div>
  );
}
