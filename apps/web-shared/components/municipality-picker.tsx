"use client";

import { useEffect, useId, useRef, useState } from "react";
import { Check, ChevronDown, X } from "lucide-react";
import { LocationSymbol } from "./location-picker";
import { foldText, useOptionHighlight } from "./use-option-highlight";
import { number } from "@shared/lib/format";
import { type Municipality, municipalityLabel } from "@shared/lib/rankings";

const everywhere = "Visa Latvija";

/**
 * Strict municipality choice by code (no free text): the cohort is the VID
 * ATVK code, so a typed place name never becomes an address-text filter.
 */
export default function MunicipalityPicker({
  value,
  options,
  onChange,
  loading = false,
}: {
  value: string;
  options: Municipality[];
  onChange: (code: string) => void;
  loading?: boolean;
}) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const selected = options.find((option) => option.code === value);
  // Until the catalogue loads, a linked code shows no label rather than a bare code.
  const display =
    value && (selected || options.length)
      ? municipalityLabel(selected ?? { code: value, name: null })
      : "";
  const [query, setQuery] = useState(display);
  const [open, setOpen] = useState(false);
  const { list, active, setActive, step, hover } = useOptionHighlight(open);
  useEffect(() => setQuery(display), [display]);
  const term = query === display ? "" : foldText(query.trim());
  const choices: (Municipality | null)[] = [
    ...(term ? [] : [null]),
    ...options.filter(
      (option) =>
        !term ||
        foldText(municipalityLabel(option)).includes(term) ||
        option.code.startsWith(term),
    ),
  ];

  function choose(option: Municipality | null) {
    onChange(option?.code ?? "");
    setQuery(option ? municipalityLabel(option) : "");
    setOpen(false);
    setActive(-1);
  }
  function close() {
    // Only a listed municipality can be chosen; anything else restores the selection.
    if (!query.trim()) onChange("");
    else setQuery(display);
    setOpen(false);
    setActive(-1);
  }

  return (
    <div
      className="industry-picker location-picker"
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) close();
      }}
    >
      <label htmlFor={id}>Pašvaldība</label>
      <div className="industry-input">
        <input
          ref={input}
          id={id}
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={open}
          aria-controls={`${id}-options`}
          aria-activedescendant={
            open && active >= 0 ? `${id}-${active}` : undefined
          }
          disabled={loading}
          autoComplete="off"
          placeholder={value && !options.length ? "Ielādē…" : everywhere}
          value={query}
          title={display || undefined}
          onFocus={() => {
            setOpen(true);
            setActive(-1);
          }}
          onClick={() => setOpen(true)}
          onChange={(event) => {
            setQuery(event.target.value);
            setOpen(true);
            setActive(-1);
          }}
          onKeyDown={(event) => {
            if (event.key === "ArrowDown" || event.key === "ArrowUp") {
              event.preventDefault();
              setOpen(true);
              step(event.key, choices.length);
            } else if (event.key === "Enter" && open) {
              event.preventDefault();
              if (active >= 0 && active < choices.length)
                choose(choices[active]);
              else if (term && choices.length === 1) choose(choices[0]);
            } else if (event.key === "Escape") {
              event.preventDefault();
              setQuery(display);
              setOpen(false);
              setActive(-1);
            }
          }}
        />
        {query ? (
          <button
            type="button"
            className="industry-clear"
            aria-label="Notīrīt pašvaldību"
            onClick={() => {
              choose(null);
              input.current?.focus();
            }}
          >
            <X size={14} />
          </button>
        ) : (
          <ChevronDown size={14} aria-hidden="true" />
        )}
      </div>
      {open && (
        <div className="industry-menu" ref={list}>
          <div role="listbox" id={`${id}-options`} aria-label="Pašvaldības">
            {choices.map((option, index) => {
              const label = option ? municipalityLabel(option) : everywhere;
              const isSelected = (option?.code ?? "") === value;
              return (
                <div
                  key={option?.code ?? "all"}
                  id={`${id}-${index}`}
                  role="option"
                  aria-selected={isSelected}
                  className="industry-option"
                  data-index={index}
                  data-highlighted={active === index || undefined}
                  onMouseEnter={() => hover(index)}
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => choose(option)}
                >
                  <LocationSymbol name={option?.name ?? ""} />
                  <span>{label}</span>
                  {option && (
                    <small title="Aktīvie uzņēmumi ar šo VID ATVK kodu">
                      {number(option.active_companies)}
                    </small>
                  )}
                  {isSelected && <Check size={14} />}
                </div>
              );
            })}
          </div>
          {!choices.length && (
            <p className="industry-empty" role="status">
              Pašvaldība nav atrasta
            </p>
          )}
        </div>
      )}
    </div>
  );
}
