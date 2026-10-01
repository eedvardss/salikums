import type { KeyboardEvent } from "react";
import Link from "next/link";
import {
  ArrowRight,
  Building2,
  ChevronLeft,
  Factory,
  FileText,
  Landmark,
  Map as MapIcon,
  MapPin,
  Users,
} from "lucide-react";
import type { LandingDesignProps } from "./types";
import { CategoryRow, ResultsBody, SearchField } from "./landing-parts";
import { useReveal } from "./apple-kit";
import {
  kindKeys,
  useLandingSearch,
  type SearchKind,
} from "./use-landing-search";
import styles from "./black.module.css";

const icons: Record<SearchKind, typeof Building2> = {
  companies: Building2,
  people: Users,
  projects: Landmark,
  procurement: FileText,
  addresses: MapPin,
  industries: Factory,
};

/** Melns: a dark Spotlight-style window. Up and Down choose the category until you type. */
export default function Black({ header, footer, mapHref }: LandingDesignProps) {
  const s = useLandingSearch("bk");
  const { mounted, shown } = useReveal(!!s.trimmed, 360);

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
    <div className={`${styles.page} ap-root`}>
      {header}
      <main className={styles.main} id="main">
        <h1 className={styles.title}>
          Atrodi. Izpēti. <span>Saliec kopā.</span>
        </h1>
        <section
          className={styles.window}
          aria-label="Meklēšana"
          data-open={shown || undefined}
        >
          <SearchField
            s={withScope}
            icon={!s.trimmed}
            leading={
              s.trimmed ? (
                <button
                  type="button"
                  className={styles.token}
                  onClick={() => {
                    s.setQuery("");
                    s.input.current?.focus();
                  }}
                  aria-label={`${s.kinds[s.kind].label}. Atgriezties pie veidiem`}
                >
                  <ChevronLeft size={14} strokeWidth={2.4} aria-hidden="true" />
                  {s.kinds[s.kind].label}
                </button>
              ) : undefined
            }
          />
          <div className={styles.body}>
            {s.trimmed || mounted ? (
              <div className={styles.found} data-shown={shown || undefined}>
                <CategoryRow s={s} className={styles.scope} />
                <div className={styles.list}>
                  <ResultsBody s={s} />
                </div>
              </div>
            ) : (
              <div className={styles.rows}>
                <div role="radiogroup" aria-label="Meklēšanas veids">
                  {kindKeys.map((key) => {
                    const Icon = icons[key];
                    return (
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
                        onKeyDown={(event) => {
                          const step =
                            event.key === "ArrowDown"
                              ? 1
                              : event.key === "ArrowUp"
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
                      >
                        <span className={styles.tile}>
                          <Icon
                            size={18}
                            strokeWidth={1.7}
                            aria-hidden="true"
                          />
                        </span>
                        <span className={styles.rowText}>
                          <strong>{s.kinds[key].label}</strong>
                          <small>{s.kinds[key].hint}</small>
                        </span>
                      </button>
                    );
                  })}
                </div>
                <Link href={mapHref} className={styles.mapRow}>
                  <span className={styles.tile}>
                    <MapIcon size={18} strokeWidth={1.7} aria-hidden="true" />
                  </span>
                  <span className={styles.rowText}>
                    <strong>Karte</strong>
                    <small>Zemes vienības, ēkas un plānojums</small>
                  </span>
                  <ArrowRight size={16} aria-hidden="true" />
                </Link>
              </div>
            )}
          </div>
          <div className={styles.hint} aria-hidden="true">
            <span>
              <i className="ap-kbd">↑</i>
              <i className="ap-kbd">↓</i>{" "}
              {s.trimmed ? "izvēlēties" : "mainīt veidu"}
            </span>
            <span>
              <i className="ap-kbd">↵</i> atvērt
            </span>
            <span>
              <i className="ap-kbd">esc</i> notīrīt
            </span>
          </div>
        </section>
      </main>
      <div className={styles.footer}>{footer}</div>
    </div>
  );
}
