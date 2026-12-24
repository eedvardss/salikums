"use client";
import { useRef } from "react";
import { Search, X } from "lucide-react";
import { listSearchField } from "./marked-row";
import styles from "./pane-search.module.css";

/** The search field on top of a list; arrow down leads into the rows. */
export default function PaneSearch({
  label,
  placeholder,
  value,
  onChange,
  onSubmit,
  autoFocus = false,
}: {
  label: string;
  placeholder: string;
  value: string;
  onChange: (value: string) => void;
  /** Runs on Enter; lists that search while typing need none. */
  onSubmit?: () => void;
  /** For a field the visitor has just asked for. */
  autoFocus?: boolean;
}) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <form
      role="search"
      className={styles.search}
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit?.();
      }}
    >
      <Search size={20} aria-hidden="true" />
      <input
        ref={input}
        {...listSearchField}
        aria-label={label}
        autoFocus={autoFocus}
        placeholder={placeholder}
        maxLength={200}
        value={value}
        autoComplete="off"
        spellCheck={false}
        enterKeyHint="search"
        onChange={(event) => onChange(event.target.value)}
      />
      {value && (
        <button
          type="button"
          aria-label="Notīrīt meklēšanu"
          onClick={() => {
            onChange("");
            input.current?.focus();
          }}
        >
          <X size={18} aria-hidden="true" />
        </button>
      )}
    </form>
  );
}
