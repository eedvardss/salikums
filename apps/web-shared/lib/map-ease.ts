/** Camera moves are instant for people who ask for less motion. */
export const easeDuration = (milliseconds: number) =>
  window.matchMedia("(prefers-reduced-motion: reduce)").matches
    ? 0
    : milliseconds;
