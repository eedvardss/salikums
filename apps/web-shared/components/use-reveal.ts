import { useState } from "react";

/** How many rows of a long list are visible: a first page, then steps on request. */
export function useReveal(first = 8, step = 20) {
  const [count, setCount] = useState(first);
  return { count, more: () => setCount((value) => value + step) };
}
