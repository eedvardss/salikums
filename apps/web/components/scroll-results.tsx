"use client";

import { useEffect, useRef, type ReactNode } from "react";

/** A bounded list with progressive loading and a keyboard-accessible fallback. */
export default function ScrollResults({
  label,
  children,
  hasMore,
  loading = false,
  error = "",
  onLoadMore,
  resetKey,
}: {
  label: string;
  children: ReactNode;
  hasMore: boolean;
  loading?: boolean;
  error?: string;
  onLoadMore: () => void;
  resetKey?: string;
}) {
  const root = useRef<HTMLDivElement>(null);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    root.current?.scrollTo({ top: 0 });
  }, [resetKey]);
  useEffect(() => {
    if (!hasMore || loading || error || !root.current || !end.current) return;
    let requested = false;
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting && !requested) {
          requested = true;
          onLoadMore();
        }
      },
      { root: root.current, rootMargin: "0px 0px 120px 0px" },
    );
    observer.observe(end.current);
    return () => observer.disconnect();
  }, [hasMore, loading, error, onLoadMore]);
  return (
    <div
      ref={root}
      className="scroll-results"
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
        {hasMore && !error && (
          <button
            type="button"
            className="text-button"
            disabled={loading}
            onClick={onLoadMore}
          >
            {loading ? "Ielādē…" : "Rādīt vēl"}
          </button>
        )}
        {loading && !hasMore && <span role="status">Ielādē…</span>}
      </div>
    </div>
  );
}
