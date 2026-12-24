import { useEffect, useState, type KeyboardEvent } from "react";

/** The search field above a list: arrow down leads from it into the rows. */
export const listSearchField = { "data-list-search": true };

/** Arrow keys move the focus between the rows: to each one's link or button. */
export function walkRows(event: KeyboardEvent<HTMLElement>) {
  const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
  if (!step || event.defaultPrevented || event.altKey || event.metaKey) return;
  const target = event.target as HTMLElement;
  const row = target.closest("[data-row]");
  const field =
    event.currentTarget.querySelector<HTMLElement>("[data-list-search]");
  if (!row && target !== field) return;
  const rows = [
    ...event.currentTarget.querySelectorAll<HTMLElement>("[data-row]"),
  ];
  const next = row
    ? rows[rows.indexOf(row as HTMLElement) + step]
    : step > 0
      ? rows[0]
      : undefined;
  const goal =
    next?.querySelector<HTMLElement>("a, button") ?? (row && step < 0 && field);
  if (!goal) return;
  event.preventDefault();
  goal.focus();
}

/** Which row the pointer or the keyboard is on; the first one to begin with. */
export function useMarkedRow(count: number, resetKey = "") {
  const [index, setIndex] = useState(0);
  useEffect(() => setIndex(0), [resetKey]);
  const marked = Math.min(index, count - 1);
  return {
    /** -1 when the list is empty. */
    marked,
    mark: setIndex,
    /** Spread on the row's element; the row's first link is the one that opens it. */
    rowProps: (row: number) => ({
      "data-row": true,
      "data-marked": row === marked || undefined,
      onMouseEnter: () => setIndex(row),
      onFocus: () => setIndex(row),
    }),
  };
}
