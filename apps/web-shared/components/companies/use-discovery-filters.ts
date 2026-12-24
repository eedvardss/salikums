import { useEffect, useRef, useState } from "react";
import {
  discoveryFields,
  discoveryQuery,
  hasInvalidRange,
  panelFields,
  parseDiscoveryQuery,
  type DiscoveryField,
} from "@shared/lib/discovery";

const typingDelayMs = 350;

const showInUrl = (query: string) =>
  window.history.replaceState(
    null,
    "",
    "/companies" + (query ? "?" + query : ""),
  );

/**
 * The editable discovery filters: a draft that reaches the URL after a typing
 * pause. `rawQuery` is the page's query string, `query` its supported part.
 */
export function useDiscoveryFilters(rawQuery: string, query: string) {
  const [draft, setDraft] = useState(() => parseDiscoveryQuery(rawQuery));
  /** Changes when the draft is replaced, to reset the pickers' own text. */
  const [draftVersion, setDraftVersion] = useState(0);
  const draftRef = useRef(draft);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  /** The query this form wrote last: its echo must not replace the draft. */
  const ownQuery = useRef<string | null>(null);
  const form = useRef<HTMLFormElement>(null);

  useEffect(() => {
    if (rawQuery !== query) showInUrl(query);
  }, [rawQuery, query]);
  useEffect(() => {
    if (ownQuery.current === query) {
      ownQuery.current = null;
      return;
    }
    cancelPendingApply();
    replaceDraft(query);
  }, [query]);
  useEffect(() => cancelPendingApply, []);

  function cancelPendingApply() {
    if (timer.current) clearTimeout(timer.current);
  }
  function replaceDraft(nextQuery: string) {
    draftRef.current = parseDiscoveryQuery(nextQuery);
    setDraft(draftRef.current);
    setDraftVersion((version) => version + 1);
  }

  function apply(values = draftRef.current) {
    cancelPendingApply();
    if (hasInvalidRange(values) || !form.current?.checkValidity()) return;
    const next = discoveryQuery(values);
    if (next === new URLSearchParams(window.location.search).toString()) return;
    ownQuery.current = next;
    // Native history keeps focus and scroll stable and synchronizes useSearchParams.
    showInUrl(next);
  }
  function setFilter(
    field: DiscoveryField,
    value: string,
    delayMs = typingDelayMs,
  ) {
    const next = { ...draftRef.current, [field]: value };
    draftRef.current = next;
    setDraft(next);
    cancelPendingApply();
    timer.current = setTimeout(() => apply(next), delayMs);
  }
  function clear() {
    cancelPendingApply();
    replaceDraft("");
    ownQuery.current = "";
    showInUrl("");
  }

  const applied = parseDiscoveryQuery(query);
  const defaults = parseDiscoveryQuery("");
  return {
    form,
    draft,
    draftVersion,
    invalid: hasInvalidRange(draft),
    /** The draft has not reached the URL yet. */
    pending: discoveryFields.some((field) => draft[field] !== applied[field]),
    hasPanelFilters: panelFields.some(
      (field) => draft[field] !== defaults[field],
    ),
    setFilter,
    apply,
    clear,
  };
}
export type DiscoveryFilterState = ReturnType<typeof useDiscoveryFilters>;
