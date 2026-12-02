"use client";
import { useLayoutEffect, useRef, type UIEvent } from "react";

/**
 * Each sidebar view remembers its own scroll position: returning to a view
 * restores it. Nothing is read or written while `paused` (search covers it).
 */
export function useMapSidebarScroll(view: string, paused: boolean) {
  const ref = useRef<HTMLDivElement>(null);
  const positions = useRef<Record<string, number>>({});
  useLayoutEffect(() => {
    if (ref.current && !paused)
      ref.current.scrollTop = positions.current[view] ?? 0;
  }, [view, paused]);
  function onScroll(event: UIEvent<HTMLDivElement>) {
    if (!paused) positions.current[view] = event.currentTarget.scrollTop;
  }
  return { ref, onScroll };
}
