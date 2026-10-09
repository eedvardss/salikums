"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { number, plural } from "@/lib/format";
import { clearSavedLists, useSavedLists } from "./use-saved-lists";
import styles from "./recent-companies.module.css";

/** Cookies page controls: what is stored and one way to delete all of it. */
export function SavedListsSettings() {
  const saved = useSavedLists();
  const [confirming, setConfirming] = useState(false);
  const [cleared, setCleared] = useState(false);
  const status = useRef<HTMLParagraphElement>(null);
  // The buttons go away with the lists; keep focus on the result.
  useEffect(() => {
    if (cleared) status.current?.focus();
  }, [cleared]);
  const lists = saved?.lists ?? [];
  const companies = lists.reduce((sum, item) => sum + item.companies.length, 0);
  const notes = lists.reduce(
    (sum, item) => sum + item.companies.filter((entry) => entry.note).length,
    0,
  );
  const summary = !saved
    ? "Pārbauda šī pārlūka saglabātos sarakstus…"
    : !saved.available
      ? "Šis pārlūks neļauj vietnei izmantot localStorage, tāpēc saraksti netiek glabāti."
      : lists.length
        ? `Šajā pārlūkā ${plural(lists.length, "saglabāts", "saglabāti")} ${number(lists.length)} ${plural(lists.length, "saraksts", "saraksti")} ar ${number(companies)} ${plural(companies, "ierakstu", "ierakstiem")}${notes ? ` un ${number(notes)} ${plural(notes, "piezīmi", "piezīmēm")}` : ""}.`
        : cleared
          ? "Visi saglabātie saraksti dzēsti."
          : "Šajā pārlūkā nav saglabātu sarakstu.";
  return (
    <div className={styles.settings}>
      <div className={styles.settingsRow}>
        <p role="status" ref={status} tabIndex={-1}>
          {summary}
        </p>
        {lists.length > 0 && !confirming && (
          <span>
            <Link className="text-action" href="/saved">
              Atvērt
            </Link>{" "}
            ·{" "}
            <button
              type="button"
              className="text-action"
              onClick={() => setConfirming(true)}
            >
              Dzēst visus sarakstus
            </button>
          </span>
        )}
      </div>
      {lists.length > 0 && confirming && (
        <div className={styles.settingsRow}>
          <p>
            Dzēst visus sarakstus un piezīmes šajā pārlūkā? To nevar atsaukt.
          </p>
          <span>
            <button
              type="button"
              className="text-action"
              autoFocus
              onClick={() => {
                clearSavedLists();
                setConfirming(false);
                setCleared(true);
              }}
            >
              Jā, dzēst
            </button>{" "}
            ·{" "}
            <button
              type="button"
              className="text-action"
              onClick={() => setConfirming(false)}
            >
              Atcelt
            </button>
          </span>
        </div>
      )}
    </div>
  );
}
