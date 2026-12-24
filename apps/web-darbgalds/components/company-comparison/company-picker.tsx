"use client";
import { useState } from "react";
import { statusLabel } from "@shared/lib/format";
import PaneHeader from "../workbench/pane-header";
import { PaneNote } from "../workbench/pane-parts";
import PaneSearch from "../workbench/pane-search";
import { useCompanySuggestions } from "@shared/components/use-company-suggestions";
import { useRecentCompanies } from "@shared/components/use-recent-companies";
import styles from "./company-picker.module.css";

const MIN_LETTERS = 2;

/** Finds a company by name or number; recently viewed ones wait below the field. */
export function CompanyPicker({
  title,
  exclude,
  pending,
  onChoose,
  onCancel,
}: {
  title: string;
  /** The company on the other side. */
  exclude?: string;
  pending: boolean;
  onChoose: (id: string) => void;
  onCancel?: () => void;
}) {
  const [query, setQuery] = useState("");
  const suggestions = useCompanySuggestions(query, 10);
  const recent = useRecentCompanies();
  const searching = query.trim().length >= MIN_LETTERS;
  const choices = (
    searching
      ? suggestions.items.map((company) => ({
          id: company.registration_number,
          name: company.name,
          note: statusLabel(company.status),
        }))
      : (recent?.items ?? []).map(({ id, name }) => ({ id, name, note: "" }))
  ).filter(({ id }) => id !== exclude);
  return (
    <>
      <PaneHeader title={title}>
        {onCancel && (
          <button type="button" className="text-action" onClick={onCancel}>
            Atcelt
          </button>
        )}
      </PaneHeader>
      <PaneSearch
        label={title}
        placeholder="Nosaukums vai reģistrācijas numurs"
        value={query}
        onChange={setQuery}
        autoFocus={!!onCancel}
        onSubmit={() => searching && choices[0] && onChoose(choices[0].id)}
      />
      <div role="status">
        <PickerNote
          pending={pending}
          searching={searching}
          found={choices.length}
          suggestions={suggestions}
        />
      </div>
      <ul className={styles.choices}>
        {choices.map(({ id, name, note }) => (
          <li key={id} data-row>
            <button
              type="button"
              disabled={pending}
              onClick={() => onChoose(id)}
            >
              <strong>{name}</strong>
              <span>{[id, note].filter(Boolean).join(" · ")}</span>
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}

function PickerNote({
  pending,
  searching,
  found,
  suggestions,
}: {
  pending: boolean;
  searching: boolean;
  found: number;
  suggestions: ReturnType<typeof useCompanySuggestions>;
}) {
  if (pending) return <PaneNote>Ielādē salīdzinājumu…</PaneNote>;
  if (!searching)
    return (
      <PaneNote>
        {found
          ? "Nesen skatītie uzņēmumi:"
          : "Raksti uzņēmuma nosaukumu vai reģistrācijas numuru, vismaz 2 rakstzīmes."}
      </PaneNote>
    );
  if (suggestions.loading) return <PaneNote>Meklē uzņēmumus…</PaneNote>;
  if (suggestions.failed)
    return (
      <PaneNote>
        Meklēšana neizdevās.{" "}
        <button
          type="button"
          className="text-button"
          onClick={suggestions.retry}
        >
          Mēģināt vēlreiz
        </button>
      </PaneNote>
    );
  if (suggestions.finished && !found)
    return (
      <PaneNote>
        Nav atrasts cits uzņēmums. Precizē nosaukumu vai reģistrācijas numuru.
      </PaneNote>
    );
  return null;
}
