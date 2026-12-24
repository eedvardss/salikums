"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { LoadError, SkeletonRows } from "@design/scroll-results";

export type LoadErrorProps = {
  message: string;
  /** Nothing is listed yet. */
  initial: boolean;
  retrying: boolean;
  onRetry: () => void;
};

/** A keyboard-scrollable, bounded list that loads as its end approaches. */
export default function ScrollResults({
  label,
  children,
  hasMore,
  loading = false,
  initialLoading = false,
  error = "",
  onLoadMore,
  resetKey,
  className = "",
  flow = false,
}: {
  label: string;
  children: ReactNode;
  hasMore: boolean;
  loading?: boolean;
  initialLoading?: boolean;
  error?: string;
  onLoadMore: () => void;
  resetKey?: string;
  className?: string;
  /** Grow with the page and load as the window scrolls, instead of a bounded box. */
  flow?: boolean;
}) {
  const root = useRef<HTMLDivElement>(null);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!flow) root.current?.scrollTo({ top: 0 });
  }, [resetKey, flow]);
  useEffect(() => {
    if (!hasMore || loading || error || !root.current || !end.current) return;
    let requested = false;
    // Loading is driven by vertical proximity, including while wide tables
    // are scrolled to their rightmost columns.
    const horizontalMargin = root.current.scrollWidth;
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting && !requested) {
          requested = true;
          onLoadMore();
        }
      },
      flow
        ? { root: null, rootMargin: "0px 0px 600px 0px" }
        : {
            root: root.current,
            rootMargin: `0px ${horizontalMargin}px 120px ${horizontalMargin}px`,
          },
    );
    observer.observe(end.current);
    return () => observer.disconnect();
  }, [hasMore, loading, error, onLoadMore, flow]);
  return (
    <div
      ref={root}
      className={`scroll-results${flow ? " scroll-flow" : ""} ${className}`}
      role="region"
      aria-label={label}
      tabIndex={flow ? undefined : 0}
      aria-busy={loading}
    >
      {error && (
        <LoadError
          message={error}
          initial={initialLoading}
          retrying={loading}
          onRetry={onLoadMore}
        />
      )}
      {initialLoading && loading && !error ? (
        <div role="status">
          <span className="sr-only">Ielādē rezultātus…</span>
          <SkeletonRows />
        </div>
      ) : (
        children
      )}
      <div ref={end} className="scroll-results-end">
        {loading && !initialLoading && <span role="status">Ielādē…</span>}
      </div>
    </div>
  );
}
