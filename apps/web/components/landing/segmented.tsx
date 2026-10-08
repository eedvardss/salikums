"use client";

import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import type { KeyboardEvent } from "react";
import { searchKindKeys, searchKinds } from "../use-universal-search";
import type { LandingSearch } from "./use-landing-search";

/**
 * Keeps a panel mounted long enough to animate out, and flips `shown` one beat
 * after mounting so the open transition actually runs.
 */
const revealCloseMs = 480;
export function useReveal(open: boolean) {
  const [mounted, setMounted] = useState(false);
  const [shown, setShown] = useState(false);
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    if (open) {
      setMounted(true);
      timer = setTimeout(() => setShown(true), 24);
    } else {
      setShown(false);
      timer = setTimeout(() => setMounted(false), revealCloseMs);
    }
    return () => clearTimeout(timer);
  }, [open]);
  return { mounted, shown };
}

/**
 * iOS-style segmented control: one sliding thumb behind equal-weight labels.
 * The thumb is measured, so labels can be any width and the row can scroll.
 */
export function Segmented({ search }: { search: LandingSearch }) {
  const track = useRef<HTMLDivElement>(null);
  const [thumb, setThumb] = useState({ x: 0, w: 0, ready: false });

  const measure = useCallback(() => {
    const active = track.current?.querySelector<HTMLElement>(
      '[aria-checked="true"]',
    );
    if (!active) return;
    setThumb((previous) => ({
      x: active.offsetLeft,
      w: active.offsetWidth,
      ready: previous.ready || previous.w > 0,
    }));
  }, []);

  useLayoutEffect(measure, [measure, search.kind]);
  useEffect(() => {
    const element = track.current;
    if (!element) return;
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    void document.fonts?.ready.then(measure);
    return () => observer.disconnect();
  }, [measure]);

  // Keep the chosen segment visible when the row scrolls (phones).
  useEffect(() => {
    const active = track.current?.querySelector<HTMLElement>(
      '[aria-checked="true"]',
    );
    const scroller = track.current?.parentElement;
    if (!active || !scroller || scroller.scrollWidth <= scroller.clientWidth)
      return;
    scroller.scrollTo({
      left: active.offsetLeft - (scroller.clientWidth - active.offsetWidth) / 2,
      behavior: "smooth",
    });
  }, [search.kind]);

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const step =
      event.key === "ArrowRight" || event.key === "ArrowDown"
        ? 1
        : event.key === "ArrowLeft" || event.key === "ArrowUp"
          ? -1
          : 0;
    if (!step) return;
    event.preventDefault();
    const next =
      searchKindKeys[
        (searchKindKeys.indexOf(search.kind) + step + searchKindKeys.length) %
          searchKindKeys.length
      ];
    search.setKind(next);
    track.current?.querySelector<HTMLElement>(`[data-kind="${next}"]`)?.focus();
  }

  return (
    <div className="ap-seg-scroll">
      <div
        ref={track}
        className="ap-seg"
        role="radiogroup"
        aria-label="Meklēšanas veids"
        onKeyDown={onKeyDown}
      >
        <span
          className="ap-seg-thumb"
          data-ready={thumb.ready || undefined}
          style={{ transform: `translateX(${thumb.x}px)`, width: thumb.w }}
          aria-hidden="true"
        />
        {searchKindKeys.map((key) => (
          <button
            key={key}
            type="button"
            role="radio"
            aria-checked={search.kind === key}
            tabIndex={search.kind === key ? 0 : -1}
            data-kind={key}
            onClick={() => search.setKind(key)}
          >
            {searchKinds[key].label}
          </button>
        ))}
      </div>
    </div>
  );
}
