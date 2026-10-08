"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { useRouter, useSearchParams } from "next/navigation";

export const searchKinds = {
  companies: {
    label: "Uzņēmumi",
    placeholder: "Nosaukums vai numurs",
    hint: "Finanses, cilvēki un saistības",
    question: "Kuru uzņēmumu meklē?",
  },
  people: {
    label: "Cilvēki",
    placeholder: "Vārds un uzvārds",
    hint: "Publiskās lomas un saistītie uzņēmumi",
    question: "Kuru cilvēku meklē?",
  },
  projects: {
    label: "Projekti",
    placeholder: "Nosaukums vai numurs",
    hint: "Finansējums un dalībnieki",
    question: "Kuru projektu meklē?",
  },
  procurement: {
    label: "Līgumi",
    placeholder: "Līgums vai pasūtītājs",
    hint: "Iepirkumi, pasūtītāji, piegādātāji",
    question: "Kuru līgumu meklē?",
  },
  addresses: {
    label: "Adreses",
    placeholder: "Iela vai adrese",
    hint: "Vieta kartē un uzņēmumi tajā",
    question: "Kuru adresi meklē?",
  },
  industries: {
    label: "Nozares",
    placeholder: "Nozare vai NACE kods",
    hint: "Darbības jomas un NACE kodi",
    question: "Kuru nozari meklē?",
  },
} as const;
export type SearchKind = keyof typeof searchKinds;
export const kindKeys = Object.keys(searchKinds) as SearchKind[];

export type SearchHit = {
  id: string;
  kind: SearchKind;
  title: string;
  description: string;
  href: string;
  status?: string;
};
type ResponseData = {
  items: SearchHit[];
  total: number;
  next_offset: number | null;
  unavailable: SearchKind[];
};
const empty: ResponseData = {
  items: [],
  total: 0,
  next_offset: null,
  unavailable: [],
};
const validKind = (value: string | null): SearchKind =>
  value && Object.hasOwn(searchKinds, value)
    ? (value as SearchKind)
    : "companies";

export type SearchState =
  "idle" | "short" | "loading" | "ready" | "empty" | "unavailable" | "error";

export const hitId = (prefix: string, index: number) => `${prefix}-${index}`;

/**
 * Shared behaviour for the Fokuss design studies: the real /api/v1/search
 * endpoint, cancellation and stale-response protection, URL state and keyboard
 * selection. Rendering is left to each design.
 */
export function useLandingSearch(idPrefix = "fl") {
  const router = useRouter();
  const params = useSearchParams();
  const syncedParams = useRef(params.toString());
  const [query, setQuery] = useState(params.get("q") || "");
  const [kind, setKind] = useState<SearchKind>(validKind(params.get("kind")));
  const [data, setData] = useState<ResponseData>(empty);
  const [busy, setBusy] = useState(false);
  const [settled, setSettled] = useState(false);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [active, setActive] = useState(-1);
  const [wantOpen, setWantOpen] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const pending = useRef<AbortController | null>(null);
  const identity = useRef("");
  const trimmed = query.trim();
  const key = kind + ":" + trimmed;
  identity.current = key;

  useEffect(() => {
    const nextParams = params.toString();
    // Restore navigation changes, but never replay our own trimmed URL into
    // the editable draft: it may already contain a space or newer keystrokes.
    if (nextParams === syncedParams.current) return;
    syncedParams.current = nextParams;
    setQuery(params.get("q") || "");
    setKind(validKind(params.get("kind")));
  }, [params]);

  async function fetchPage(
    offset: number,
    controller: AbortController,
    requestedKey: string,
  ) {
    const response = await fetch(
      "/api/v1/search?" +
        new URLSearchParams({ q: trimmed, kind, offset: String(offset) }),
      { signal: controller.signal },
    );
    if (!response.ok) throw new Error("Neizdevās ielādēt rezultātus.");
    const result: ResponseData = await response.json();
    if (controller.signal.aborted || identity.current !== requestedKey) return;
    if (offset && result.unavailable.length)
      throw new Error("Avots īslaicīgi nav pieejams.");
    if (offset && !result.items.length && result.next_offset != null)
      throw new Error("Neizdevās ielādēt nākamos rezultātus.");
    setData((previous) => ({
      ...result,
      items: offset
        ? Array.from(
            new Map(
              [...previous.items, ...result.items].map((hit) => [
                hit.kind + hit.id,
                hit,
              ]),
            ).values(),
          )
        : result.items,
    }));
    setSettled(true);
  }

  useEffect(() => {
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    const q = trimmed;
    setActive(-1);
    setError("");
    setSettled(false);
    if (q.length < 2) {
      setData(empty);
      setWantOpen(false);
    }
    setBusy(q.length >= 2);
    const timer = setTimeout(async () => {
      const url = new URL(window.location.href);
      if (q) url.searchParams.set("q", q);
      else url.searchParams.delete("q");
      if (kind !== "companies") url.searchParams.set("kind", kind);
      else url.searchParams.delete("kind");
      if (url.href !== window.location.href) {
        syncedParams.current = url.searchParams.toString();
        window.history.replaceState(null, "", url);
      }
      if (q.length < 2) {
        pending.current = null;
        return;
      }
      try {
        await fetchPage(0, controller, key);
      } catch (e) {
        if (!controller.signal.aborted) {
          setError(e instanceof Error ? e.message : "Meklēšana nav pieejama.");
          setData(empty);
        }
      } finally {
        if (pending.current === controller) {
          pending.current = null;
          setBusy(false);
        }
      }
    }, 200);
    return () => {
      clearTimeout(timer);
      controller.abort();
      pending.current?.abort();
    };
    // The request closes over its query and rejects stale responses by identity.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, retry]);

  const loadMore = useCallback(async () => {
    if (pending.current || data.next_offset == null) return;
    const controller = new AbortController();
    pending.current = controller;
    const requested = identity.current;
    setBusy(true);
    setError("");
    try {
      await fetchPage(data.next_offset, controller, requested);
    } catch (e) {
      if (!controller.signal.aborted && identity.current === requested)
        setError(e instanceof Error ? e.message : "Avots nav pieejams.");
    } finally {
      if (pending.current === controller) {
        pending.current = null;
        setBusy(false);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data.next_offset, kind, trimmed]);

  // Keep the selected row inside the bounded list without scrolling the page.
  useEffect(() => {
    const hit = document.getElementById(hitId(idPrefix, active));
    const scroller = hit?.closest<HTMLElement>(".scroll-results");
    if (!hit || !scroller) return;
    const target = hit.getBoundingClientRect();
    const bounds = scroller.getBoundingClientRect();
    if (target.bottom > bounds.bottom)
      scroller.scrollTop += target.bottom - bounds.bottom + 4;
    if (target.top < bounds.top)
      scroller.scrollTop -= bounds.top - target.top + 4;
  }, [active, idPrefix]);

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

  const submit = useCallback(() => {
    if (error) setRetry((value) => value + 1);
    else if (trimmed.length < 2) input.current?.focus();
    else if (!settled) setWantOpen(true);
    else open();
  }, [error, trimmed, settled, open]);

  const clear = useCallback(() => {
    setQuery("");
    setActive(-1);
    input.current?.focus();
  }, []);

  const move = useCallback(
    (step: number) => {
      const count = data.items.length;
      setActive((previous) =>
        previous < 0
          ? step > 0
            ? 0
            : count - 1
          : Math.min(count - 1, Math.max(0, previous + step)),
      );
    },
    [data.items.length],
  );

  const onKeyDown = useCallback(
    (event: KeyboardEvent<HTMLInputElement>) => {
      if (event.key === "Escape") {
        if (active >= 0) setActive(-1);
        else if (query) setQuery("");
        return;
      }
      if (!listReady) return;
      const steps: Record<string, number> = {
        ArrowDown: 1,
        ArrowUp: -1,
        PageDown: 6,
        PageUp: -6,
      };
      if (event.key in steps) {
        event.preventDefault();
        move(steps[event.key]);
      }
    },
    [active, listReady, move, query],
  );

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

  return {
    idPrefix,
    kinds: searchKinds,
    kind,
    setKind,
    query,
    setQuery,
    trimmed,
    data,
    busy,
    settled,
    error,
    active,
    setActive,
    input,
    state,
    listReady,
    submit,
    clear,
    loadMore,
    retry: () => setRetry((value) => value + 1),
    onKeyDown,
    key,
  };
}
export type LandingSearch = ReturnType<typeof useLandingSearch>;
