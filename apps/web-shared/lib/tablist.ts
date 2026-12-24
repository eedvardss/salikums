/**
 * Arrow-key movement in a horizontal tab list (WAI-ARIA tabs pattern): the index
 * of the tab that `key` moves focus to from `index`, wrapping at both ends, or
 * null when the key is not a tab-list key.
 */
export function tabKeyTarget(
  key: string,
  index: number,
  count: number,
): number | null {
  if (key === "Home") return 0;
  if (key === "End") return count - 1;
  if (key === "ArrowRight" || key === "ArrowLeft")
    return (index + (key === "ArrowRight" ? 1 : -1) + count) % count;
  return null;
}
