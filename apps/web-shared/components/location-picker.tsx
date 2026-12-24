"use client";

import { useId, useRef, useState } from "react";
import { Check, ChevronDown, MapPin, X } from "lucide-react";
import symbols from "@shared/lib/location-symbols.json";
import { foldText, useOptionHighlight } from "./use-option-highlight";

type PlaceSymbol = { label: string; symbol: string; public_use: boolean };
const places: Record<string, PlaceSymbol> = symbols.places;
const placeLabel = (name: string) => places[name]?.label || name;
/**
 * Municipal coats of arms are switched off until their use is cleared (most need the
 * municipality's permission or are unreviewed); every place shows the map pin instead.
 * The images and their manifest stay in the repo so this can simply be turned back on.
 */
const COATS_OF_ARMS_ENABLED = false;

export function LocationSymbol({ name }: { name: string }) {
  const place = places[name];
  const [failed, setFailed] = useState(false);
  const showCrest =
    COATS_OF_ARMS_ENABLED &&
    place &&
    (place.public_use || process.env.NODE_ENV === "development");
  return (
    <span className="location-symbol" aria-hidden="true">
      {showCrest && !failed ? (
        <img
          src={place.symbol}
          alt=""
          width={20}
          height={24}
          onError={() => setFailed(true)}
        />
      ) : (
        <MapPin size={17} strokeWidth={1.5} />
      )}
    </span>
  );
}

export default function LocationPicker({
  value,
  options,
  onChange,
}: {
  value: string;
  options: { municipality: string }[];
  onChange: (value: string) => void;
}) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const { list, active, setActive, step, hover } = useOptionHighlight(open);
  const term = foldText(value.trim());
  const matches = options.filter(({ municipality }) =>
    foldText(placeLabel(municipality)).includes(term),
  );

  function choose(location: string) {
    onChange(location);
    setOpen(false);
    setActive(-1);
  }

  return (
    <div
      className="industry-picker location-picker"
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
    >
      <label htmlFor={id}>Atrašanās vieta</label>
      <div className="industry-input">
        <input
          ref={input}
          id={id}
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={open && matches.length > 0}
          aria-controls={`${id}-options`}
          aria-activedescendant={
            open && active >= 0 ? `${id}-${active}` : undefined
          }
          autoComplete="off"
          placeholder="Pilsēta, novads vai adrese"
          maxLength={120}
          value={value}
          onFocus={() => {
            setOpen(true);
            setActive(-1);
          }}
          onClick={() => setOpen(true)}
          onChange={(event) => {
            onChange(event.target.value);
            setOpen(true);
            setActive(-1);
          }}
          onKeyDown={(event) => {
            if (event.key === "ArrowDown" || event.key === "ArrowUp") {
              event.preventDefault();
              setOpen(true);
              step(event.key, matches.length);
            } else if (
              event.key === "Enter" &&
              open &&
              active >= 0 &&
              matches[active]
            ) {
              event.preventDefault();
              choose(matches[active].municipality);
            } else if (event.key === "Escape") {
              event.preventDefault();
              setOpen(false);
              setActive(-1);
            }
          }}
        />
        {value ? (
          <button
            type="button"
            className="industry-clear"
            aria-label="Notīrīt atrašanās vietu"
            onClick={() => {
              onChange("");
              setActive(-1);
              setOpen(true);
              input.current?.focus();
            }}
          >
            <X size={14} />
          </button>
        ) : (
          <ChevronDown size={14} aria-hidden="true" />
        )}
      </div>
      {open && matches.length > 0 && (
        <div className="industry-menu" ref={list}>
          <div
            role="listbox"
            id={`${id}-options`}
            aria-label="Atrašanās vietas"
          >
            {matches.map(({ municipality }, index) => (
              <div
                key={municipality}
                id={`${id}-${index}`}
                role="option"
                aria-selected={municipality === value}
                className="industry-option"
                data-index={index}
                data-highlighted={active === index || undefined}
                onMouseEnter={() => hover(index)}
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => choose(municipality)}
              >
                <LocationSymbol name={municipality} />
                <span>{placeLabel(municipality)}</span>
                {municipality === value && <Check size={14} />}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
