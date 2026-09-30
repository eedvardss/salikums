"use client";

import { useEffect, useRef, type ReactNode } from "react";

/** A keyboard-scrollable, bounded list that loads as its end approaches. */
export default function ScrollResults({
  label,
  children,
  hasMore,
  loading = false,
  error = "",
  onLoadMore,
  resetKey,
  className = "",
}: {
  label: string;
  children: ReactNode;
  hasMore: boolean;
  loading?: boolean;
  error?: string;
  onLoadMore: () => void;
  resetKey?: string;
  className?: string;
}) {
  const root = useRef<HTMLDivElement>(null);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    root.current?.scrollTo({ top: 0 });
  }, [resetKey]);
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
      {
        root: root.current,
        rootMargin: `0px ${horizontalMargin}px 120px ${horizontalMargin}px`,
      },
    );
    observer.observe(end.current);
    return () => observer.disconnect();
  }, [hasMore, loading, error, onLoadMore]);
  return (
    <div
      ref={root}
      className={`scroll-results ${className}`}
      role="region"
      aria-label={label}
      tabIndex={0}
      aria-busy={loading}
    >
      {error && (
        <div className="scroll-results-error" role="alert">
          {error}{" "}
          <button
            type="button"
            className="text-button"
            disabled={loading}
            onClick={onLoadMore}
          >
            {loading ? "Ielādē…" : "Mēģināt vēlreiz"}
          </button>
        </div>
      )}
      {children}
      <div ref={end} className="scroll-results-end">
        {loading && <span role="status">Ielādē…</span>}
      </div>
    </div>
  );
}
