"use client";

import { useRef, useState } from "react";
import { number, plural } from "@shared/lib/format";
import {
  recentViewLabel,
  type RecentCompany,
} from "@shared/lib/recent-companies";
import {
  clearRecentCompanies,
  setRecentCompaniesEnabled,
  useRecentCompanies,
} from "./use-recent-companies";
import styles from "@design/recent-companies.module.css";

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
