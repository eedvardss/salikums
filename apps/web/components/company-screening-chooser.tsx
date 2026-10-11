"use client";
import { useId, useState } from "react";
import { ArrowRight, LoaderCircle, Search } from "lucide-react";
import { useCompanySuggestions } from "./use-company-suggestions";
import { number, statusLabel } from "@/lib/format";
import {
  type ScreeningCandidate,
  type ScreeningItem,
  invalidReason,
} from "@/lib/screening";
import styles from "./company-screening.module.css";

export function CandidateButton({
  candidate,
  onChoose,
  busy,
}: {
  candidate: ScreeningCandidate;
  onChoose: (id: string) => void;
  busy: boolean;
}) {
  return (
    <li>
      <button
        type="button"
        className={styles.candidate}
        disabled={busy}
        onClick={() => onChoose(candidate.registration_number)}
        aria-label={`Izvēlēties ${candidate.legal_name || candidate.name}, ${candidate.registration_number}`}
      >
        <span>
          <strong>{candidate.legal_name || candidate.name}</strong>
          <small>
            {candidate.registration_number} · {statusLabel(candidate.status)}
            {candidate.address ? ` · ${candidate.address}` : ""}
          </small>
        </span>
        <ArrowRight size={15} aria-hidden="true" />
      </button>
    </li>
  );
}

export function OtherCompany({
  onChoose,
  busy,
  autoOpen,
}: {
  onChoose: (id: string) => void;
  busy: boolean;
  autoOpen: boolean;
}) {
  const id = useId();
  const [open, setOpen] = useState(autoOpen);
  const [query, setQuery] = useState("");
  const suggestions = useCompanySuggestions(query, 5, open);
  if (!open)
    return (
      <button
        type="button"
        className="text-button"
        onClick={() => setOpen(true)}
      >
        Meklēt citu uzņēmumu
      </button>
    );
  return (
    <div className={styles.search}>
      <label htmlFor={id}>Meklēt uzņēmumu</label>
      <div className={styles.searchField}>
        <Search size={15} aria-hidden="true" />
        <input
          id={id}
          value={query}
          autoComplete="off"
          spellCheck={false}
          placeholder="Nosaukums vai reģistrācijas numurs"
          onChange={(event) => setQuery(event.target.value)}
        />
        {suggestions.loading && (
          <LoaderCircle size={15} className="spin" aria-hidden="true" />
        )}
      </div>
      <p className={styles.searchStatus} role="status">
        {suggestions.loading
          ? "Meklē…"
          : suggestions.failed
            ? "Meklēšana neizdevās."
            : suggestions.finished && !suggestions.items.length
              ? "Nekas nav atrasts."
              : ""}
      </p>
      {!!suggestions.items.length && (
        <ul className={styles.candidates}>
          {suggestions.items.map((company) => (
            <CandidateButton
              key={company.registration_number}
              candidate={{ ...company, legal_name: null, legal_form: null }}
              onChoose={onChoose}
              busy={busy}
            />
          ))}
        </ul>
      )}
    </div>
  );
}

export function Chooser({
  item,
  onChoose,
  busy,
  error,
}: {
  item: ScreeningItem;
  onChoose: (id: string) => void;
  busy: boolean;
  error: string;
}) {
  const ambiguous = item.resolution === "ambiguous";
  const message =
    item.resolution === "invalid"
      ? invalidReason(item.reason)
      : ambiguous
        ? item.inactive_exact
          ? "Precīzi sakrīt tikai neaktīvs uzņēmums; ir arī aktīvi uzņēmumi ar līdzīgu nosaukumu. Izvēlies pareizo:"
          : item.form_mismatch
            ? "Precīzs nosaukums atrasts tikai ar citu uzņēmējdarbības formu. Izvēlies uzņēmumu:"
            : `Šādu nosaukumu ${item.candidate_total > item.candidates.length ? `ir vismaz ${number(item.candidate_total)} uzņēmumiem` : "ir vairākiem uzņēmumiem"}. Izvēlies pareizo:`
        : /^(?:LV)?[\d\s.-]+$/i.test(item.input)
          ? "Šāds reģistrācijas numurs datu kopijā nav atrasts."
          : item.candidates.length
            ? "Precīza nosaukuma nav. Līdzīgi nosaukumi (izvēlies, ja kāds ir pareizs):"
            : "Precīza vai līdzīga nosaukuma nav.";
  return (
    <div className={styles.chooser}>
      <p>{message}</p>
      {item.resolution !== "invalid" && (
        <>
          {!!item.candidates.length && (
            <ul className={styles.candidates}>
              {item.candidates.map((candidate) => (
                <CandidateButton
                  key={candidate.registration_number}
                  candidate={candidate}
                  onChoose={onChoose}
                  busy={busy}
                />
              ))}
            </ul>
          )}
          <OtherCompany
            onChoose={onChoose}
            busy={busy}
            autoOpen={!item.candidates.length}
          />
        </>
      )}
      {busy && (
        <p className={styles.rowStatus}>
          <LoaderCircle size={14} className="spin" aria-hidden="true" /> Ielādē
          izvēlēto uzņēmumu…
        </p>
      )}
      {error && (
        <p className={styles.rowError} role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
