import { useCallback, useEffect, useRef, useState } from "react";
import type { ChangeEvent, KeyboardEvent } from "react";
import { useRouter } from "next/navigation";
import { number, plural } from "../../lib/format";
import { searchKinds, useUniversalSearch } from "../use-universal-search";

type SearchState =
  "idle" | "short" | "loading" | "ready" | "empty" | "unavailable" | "error";

export const resultListId = "wh-list";
export const hitId = (index: number) => `wh-${index}`;
export const emptySearchHint =
  "Pamēģini citu rakstību vai citu meklēšanas veidu.";
const unavailableMessage = "Avots īslaicīgi nav pieejams.";
const keySteps: Record<string, number> = {
  ArrowDown: 1,
  ArrowUp: -1,
  PageDown: 6,
  PageUp: -6,
};

/** The homepage combobox: shared search results plus keyboard selection. */
export function useLandingSearch() {
  const router = useRouter();
  const [active, setActive] = useState(-1);
  const [wantOpen, setWantOpen] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const search = useUniversalSearch({
    debounceMs: 200,
    messages: {
      failed: "Neizdevās ielādēt rezultātus.",
      unavailable: unavailableMessage,
    },
    onQueryChange: (trimmed) => {
      setActive(-1);
      if (trimmed.length < 2) setWantOpen(false);
    },
  });
  const { query, setQuery, trimmed, data, settled, error } = search;

  // Keep the selected row inside the bounded list without scrolling the page.
  useEffect(() => {
    const hit = document.getElementById(hitId(active));
    const scroller = hit?.closest<HTMLElement>(".scroll-results");
    if (!hit || !scroller) return;
    const target = hit.getBoundingClientRect();
    const bounds = scroller.getBoundingClientRect();
    if (target.bottom > bounds.bottom)
      scroller.scrollTop += target.bottom - bounds.bottom + 4;
    if (target.top < bounds.top)
      scroller.scrollTop -= bounds.top - target.top + 4;
  }, [active]);

  const listReady = settled && data.items.length > 0;

  const open = useCallback(() => {
    const items = data.items;
    if (!items.length) return;
    if (active >= 0) {
      router.push(items[active].href);
    } else if (
      items.length === 1 ||
      (/^\d{8,}$/.test(trimmed) && items[0].id === trimmed)
    ) {
      router.push(items[0].href);
    } else {
      // A name matches many records: highlight the best one rather than guess.
      setActive(0);
    }
  }, [active, data.items, router, trimmed]);

  useEffect(() => {
    if (!wantOpen || !settled) return;
    setWantOpen(false);
    open();
  }, [wantOpen, settled, open]);

  function submit() {
    if (error) search.retry();
    else if (trimmed.length < 2) input.current?.focus();
    else if (!settled) setWantOpen(true);
    else open();
  }

  function clear() {
    setQuery("");
    setActive(-1);
    input.current?.focus();
  }

  function move(step: number) {
    const count = data.items.length;
    setActive((previous) =>
      previous < 0
        ? step > 0
          ? 0
          : count - 1
        : Math.min(count - 1, Math.max(0, previous + step)),
    );
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Escape") {
      if (active >= 0) setActive(-1);
      else if (query) setQuery("");
      return;
    }
    if (!listReady || !(event.key in keySteps)) return;
    event.preventDefault();
    move(keySteps[event.key]);
  }

  const state: SearchState = !trimmed
    ? "idle"
    : trimmed.length < 2
      ? "short"
      : error && !data.items.length
        ? "error"
        : !settled
          ? data.items.length
            ? "ready"
            : "loading"
          : data.items.length
            ? "ready"
            : data.unavailable.length
              ? "unavailable"
              : "empty";

  /** "42 rezultāti", or what the search is waiting for. */
  function statusText() {
    if (state === "short") return "Ievadi vismaz 2 rakstzīmes.";
    if (state === "loading" || (state === "ready" && !settled)) return "Meklē…";
    if (state === "ready")
      return `${number(data.total)} ${plural(data.total, "rezultāts", "rezultāti")}`;
    return state === "empty" ? "Nekas nav atrasts" : "";
  }

  const kind = searchKinds[search.kind];
  const inputProps = {
    role: "combobox",
    "aria-label": `${kind.label}: ${kind.placeholder}`,
    "aria-autocomplete": "list",
    "aria-expanded": listReady,
    "aria-controls": listReady ? resultListId : undefined,
    "aria-activedescendant": active >= 0 ? hitId(active) : undefined,
    value: query,
    onChange: (event: ChangeEvent<HTMLInputElement>) =>
      setQuery(event.target.value),
    onKeyDown,
    placeholder: kind.placeholder,
    autoComplete: "off",
    spellCheck: false,
    maxLength: 200,
  } as const;

  return {
    ...search,
    active,
    setActive,
    input,
    inputProps,
    state,
    status: statusText(),
    /** Why there are no results, when the search failed. */
    failure:
      state === "error"
        ? error
        : state === "unavailable"
          ? unavailableMessage
          : "",
    submit,
    clear,
  };
}
export type LandingSearch = ReturnType<typeof useLandingSearch>;
