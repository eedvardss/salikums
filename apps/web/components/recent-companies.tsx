"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { splitCompanyTitle } from "@/lib/company-title";
import { number, plural } from "@/lib/format";
import { recentViewLabel, type RecentCompany } from "@/lib/recent-companies";
import {
  clearRecentCompanies,
  setRecentCompaniesEnabled,
  useRecentCompanies,
} from "./use-recent-companies";
import styles from "./recent-companies.module.css";

const settingsHref = "/cookies#recent-companies";
const collapsedCount = 5;

/** `<time>` with the short Latvian last-view label. */
export function RecentViewTime({
  item,
  now,
  className,
}: {
  item: RecentCompany;
  now: number;
  className?: string;
}) {
  return (
    <time
      className={className}
      dateTime={new Date(item.viewedAt).toISOString()}
      title={`Skatīts ${new Date(item.viewedAt).toLocaleString("lv-LV")}`}
    >
      {recentViewLabel(item.viewedAt, now)}
    </time>
  );
}

/** Focus the status line that replaces the controls, so focus is not lost. */
function useStatusFocus(status: string) {
  const ref = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (status) ref.current?.focus({ preventScroll: true });
  }, [status]);
  return ref;
}

/** Homepage list: shown while the search field is empty. */
export function RecentCompanyList() {
  const recent = useRecentCompanies();
  const [expanded, setExpanded] = useState(false);
  const [status, setStatus] = useState<"" | "cleared" | "off">("");
  const statusRef = useStatusFocus(status);
  if (status)
    return (
      <section className={styles.panel} aria-label="Nesen skatītie uzņēmumi">
        <p
          ref={statusRef}
          className={styles.status}
          role="status"
          tabIndex={-1}
        >
          {status === "cleared"
            ? "Skatīto uzņēmumu vēsture notīrīta."
            : "Skatītie uzņēmumi šajā pārlūkā vairs netiks saglabāti."}{" "}
          {status === "off" && (
            <Link href={settingsHref}>Mainīt iestatījumu</Link>
          )}
        </p>
      </section>
    );
  if (!recent?.items.length) return null;
  const now = Date.now();
  const items = expanded ? recent.items : recent.items.slice(0, collapsedCount);
  const hidden = recent.items.length - items.length;
  return (
    <section className={styles.panel} aria-labelledby="recent-companies-title">
      <div className={styles.head}>
        <h2 id="recent-companies-title">Nesen skatītie uzņēmumi</h2>
        <button
          type="button"
          onClick={() => {
            clearRecentCompanies();
            setStatus("cleared");
          }}
        >
          Notīrīt vēsturi
        </button>
      </div>
      <ul className={styles.list}>
        {items.map((item) => {
          const { name, form } = splitCompanyTitle(item.name);
          return (
            <li key={item.id}>
              <Link href={`/company/${encodeURIComponent(item.id)}`}>
                <span className={styles.name} title={item.name}>
                  {name}
                </span>
                <span className={styles.meta}>
                  {form ? `${form} · ` : ""}
                  {item.id}
                </span>
                <RecentViewTime item={item} now={now} className={styles.time} />
                <ChevronRight
                  className={styles.chevron}
                  size={18}
                  strokeWidth={2}
                  aria-hidden="true"
                />
              </Link>
            </li>
          );
        })}
      </ul>
      <div className={styles.foot}>
        {(hidden > 0 || expanded) && (
          <button
            type="button"
            aria-expanded={expanded}
            onClick={() => setExpanded(!expanded)}
          >
            {expanded ? "Rādīt mazāk" : `Rādīt visus (${recent.items.length})`}
          </button>
        )}
        <p>
          Saraksts glabājas tikai šajā pārlūkā.{" "}
          <button
            type="button"
            onClick={() => {
              setRecentCompaniesEnabled(false);
              setStatus("off");
            }}
          >
            Neglabāt vēsturi
          </button>
        </p>
      </div>
    </section>
  );
}

/** Controls on the cookies page: keep or stop keeping the list, clear it. */
export function RecentCompaniesSettings() {
  const recent = useRecentCompanies();
  const [cleared, setCleared] = useState(false);
  const toggle = useRef<HTMLInputElement>(null);
  const count = recent?.items.length ?? 0;
  const summary = !recent
    ? "Pārbauda šī pārlūka iestatījumu…"
    : !recent.available
      ? "Šis pārlūks neļauj vietnei izmantot localStorage, tāpēc vēsture netiek glabāta."
      : !recent.enabled
        ? "Vēsture šajā pārlūkā netiek glabāta."
        : count
          ? `Šajā pārlūkā saglabāti ${number(count)} ${plural(count, "uzņēmums", "uzņēmumi")}.`
          : cleared
            ? "Vēsture notīrīta."
            : "Vēsture šobrīd ir tukša.";
  return (
    <div className={styles.settings}>
      <label>
        <input
          ref={toggle}
          type="checkbox"
          checked={recent ? recent.enabled : true}
          disabled={!recent?.available}
          onChange={(event) => {
            setRecentCompaniesEnabled(event.target.checked);
            setCleared(false);
          }}
        />
        Saglabāt nesen skatītos uzņēmumus šajā pārlūkā
      </label>
      <div className={styles.settingsRow}>
        <p role="status">{summary}</p>
        {count > 0 && (
          <button
            type="button"
            className="text-action"
            onClick={() => {
              clearRecentCompanies();
              setCleared(true);
              // The button goes away with the list; keep focus in the controls.
              toggle.current?.focus();
            }}
          >
            Notīrīt vēsturi
          </button>
        )}
      </div>
    </div>
  );
}
