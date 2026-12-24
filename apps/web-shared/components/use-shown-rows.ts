import { useCallback, useEffect, useState } from "react";

const step = 10;

/**
 * Client-side progressive list: shows ten more rows each time the list end
 * nears and starts over whenever one of `resetDeps` changes.
 */
export function useShownRows<Row>(
  rows: readonly Row[],
  resetDeps: readonly unknown[],
) {
  const [count, setCount] = useState(step);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => setCount(step), resetDeps);
  const loadMore = useCallback(() => setCount((value) => value + step), []);
  return {
    shown: rows.slice(0, count),
    hasMore: count < rows.length,
    loadMore,
  };
}
