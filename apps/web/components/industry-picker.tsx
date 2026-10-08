"use client";

import { useEffect, useId, useRef, useState } from "react";
import { Check, ChevronDown, X } from "lucide-react";

export type IndustryOption = {
  industry: string;
  code: string;
  name: string | null;
  count: number;
};
const normalize = (s: string) =>
  s
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLocaleLowerCase("lv");
const isCode = (s: string) =>
  /^[0-9]{1,4}(?:\.[0-9]{1,2})?$/.test(s) && s.replaceAll(".", "").length <= 4;

export default function IndustryPicker({
  value,
  options,
  onChange,
  loading = false,
}: {
  value: string;
  loading?: boolean;
  options: IndustryOption[];
  onChange: (value: string) => void;
}) {
  const keyboardNavigation = useRef(false);
  const id = useId(),
    input = useRef<HTMLInputElement>(null),
    list = useRef<HTMLDivElement>(null);
  const selected = options.find(
    (o) => o.industry === value.replaceAll(".", ""),
  );
  const display = selected
    ? selected.name
      ? `${selected.name} · ${selected.industry}`
      : selected.industry
    : value.replaceAll(".", "");
  const [query, setQuery] = useState(display),
    [open, setOpen] = useState(false),
    [active, setActive] = useState(-1);
  useEffect(() => {
    setQuery(display);
  }, [display]);
  useEffect(() => {
    input.current?.setCustomValidity(
      query && query !== display && !isCode(query.trim())
        ? "Izvēlies nozari no saraksta."
        : "",
    );
  }, [query, display]);
  const term = query === display ? "" : normalize(query.trim());
  const matches = options.filter(
    (o) =>
      !term ||
      (isCode(term)
        ? o.industry.startsWith(term.replaceAll(".", ""))
        : term
            .split(/\s+/)
            .every((t) => normalize(`${o.name || ""} ${o.code}`).includes(t))),
  );
  useEffect(() => {
    if (keyboardNavigation.current && open && active >= 0)
      list.current
        ?.querySelector(`[data-index="${active}"]`)
        ?.scrollIntoView({ block: "nearest" });
  }, [active, open]);
  const choose = (option: IndustryOption) => {
    onChange(option.industry);
    setQuery(
      option.name ? `${option.name} · ${option.industry}` : option.industry,
    );
    setOpen(false);
    setActive(-1);
  };
  function finish() {
    if (!query.trim()) onChange("");
    else if (query !== display && isCode(query.trim()))
      onChange(query.trim().replaceAll(".", ""));
    setOpen(false);
  }
  return (
    <div
      className="industry-picker"
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) finish();
      }}
    >
      <label htmlFor={id}>Nozare</label>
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
          placeholder="Nosaukums vai NACE kods"
          value={query}
          title={display || undefined}
          onFocus={() => {
            setOpen(true);
            setActive(-1);
          }}
          onChange={(e) => {
            setQuery(e.target.value);
            setOpen(true);
            setActive(-1);
            if (!e.target.value) onChange("");
          }}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown" || e.key === "ArrowUp") {
              e.preventDefault();
              keyboardNavigation.current = true;
              setOpen(true);
              setActive((i) =>
                matches.length
                  ? e.key === "ArrowDown"
                    ? Math.min(i + 1, matches.length - 1)
                    : Math.max(i - 1, 0)
                  : -1,
              );
            } else if (e.key === "Enter" && open) {
              e.preventDefault();
              if (active >= 0 && matches[active]) choose(matches[active]);
              else if (isCode(query.trim())) finish();
              else if (matches.length === 1) choose(matches[0]);
              else input.current?.reportValidity();
            } else if (e.key === "Escape") {
              e.preventDefault();
              setOpen(false);
              setActive(-1);
            }
          }}
        />
        {query ? (
          <button
            type="button"
            className="industry-clear"
            aria-label="Notīrīt nozari"
            onClick={() => {
              onChange("");
              setQuery("");
              setActive(-1);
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
          <div role="listbox" id={`${id}-options`} aria-label="Nozares">
            {matches.map((o, i) => (
              <div
                key={o.industry}
                id={`${id}-${i}`}
                role="option"
                aria-selected={o.industry === value.replaceAll(".", "")}
                className="industry-option"
                data-index={i}
                data-highlighted={active === i || undefined}
                onMouseEnter={() => {
                  keyboardNavigation.current = false;
                  setActive(i);
                }}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => choose(o)}
              >
                <span>{o.name || `NACE ${o.industry}`}</span>
                <small>{o.name ? o.industry : ""}</small>
                {o.industry === value.replaceAll(".", "") && (
                  <Check size={14} />
                )}
              </div>
            ))}
          </div>
          {!matches.length && (
            <p className="industry-empty" role="status">
              Nozare nav atrasta
            </p>
          )}
        </div>
      )}
    </div>
  );
}
