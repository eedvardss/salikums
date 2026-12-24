import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";

const typingDelayMs = 350;

/**
 * Browse-page filters kept in the URL: `selection` is parsed from the current
 * URL, while the search text (`q`) is an editable draft written back after a
 * typing pause. Writes use replaceState, so they update the URL in place.
 */
export function useUrlFilters<Filters extends { q: string }>({
  path,
  parse,
  serialize,
}: {
  path: string;
  parse: (query: string) => Filters;
  serialize: (filters: Filters) => string;
}) {
  const rawQuery = useSearchParams().toString();
  const selection = parse(rawQuery);
  const [q, setQ] = useState(selection.q);
  const draft = useRef(q);
  const written = useRef(rawQuery);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    // Only navigation (back/forward, links) replaces the draft; our own
    // writes would otherwise replay trimmed text into the field.
    if (rawQuery === written.current) return;
    if (timer.current) clearTimeout(timer.current);
    written.current = rawQuery;
    draft.current = parse(rawQuery).q;
    setQ(draft.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rawQuery]);
  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
    },
    [],
  );

  function write(filters: Filters) {
    if (timer.current) clearTimeout(timer.current);
    const next = serialize(filters);
    if (next === new URLSearchParams(window.location.search).toString()) return;
    written.current = next;
    window.history.replaceState(null, "", path + (next ? "?" + next : ""));
  }
  /** Apply filter changes on top of the current selection and draft text. */
  function apply(changes: Partial<Filters> = {}) {
    write({ ...selection, q: draft.current, ...changes });
  }
  function edit(value: string) {
    draft.current = value;
    setQ(value);
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => apply(), typingDelayMs);
  }
  function reset(filters: Filters) {
    draft.current = filters.q;
    setQ(filters.q);
    write(filters);
  }

  return {
    selection,
    q,
    /** The typed text has not reached the URL yet. */
    pending: q.trim() !== selection.q.trim(),
    edit,
    apply,
    reset,
  };
}
