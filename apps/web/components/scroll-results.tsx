"use client";

import { useEffect, useRef, type ReactNode } from "react";
import styles from "./scroll-results.module.css";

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
      {initialLoading && loading && !error ? (
        <div className={styles.skeleton} role="status">
          <span className="sr-only">Ielādē rezultātus…</span>
          <div aria-hidden="true">
            {[0, 1, 2, 3].map((row) => (
              <div className={styles.row} key={row}>
                <div>
                  <span className={styles.title} />
                  <span className={styles.detail} />
                </div>
                <span className={styles.value} />
              </div>
            ))}
          </div>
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
