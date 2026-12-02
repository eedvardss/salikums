import { useEffect } from "react";

/**
 * Arriving with `#details` (or with a new server-provided section) keeps the detail
 * tabs at the top of the screen while their panel is still loading and growing,
 * until the visitor scrolls, taps or types, or six seconds pass.
 */
export function useDetailsFragment(section: string) {
  useEffect(() => {
    // Streamed loading shells do not contain the fragment target yet.
    if (window.location.hash !== "#details") return;
    const target = document.getElementById("details");
    if (!target) return;
    const scroll = () =>
      target.scrollIntoView({ behavior: "instant", block: "start" });
    scroll();
    // A short loading panel may not allow enough scroll until its data arrives.
    const observer = new ResizeObserver(scroll);
    observer.observe(target);
    const events = ["pointerdown", "wheel", "touchstart", "keydown"] as const;
    const stop = () => {
      observer.disconnect();
      events.forEach((event) => window.removeEventListener(event, stop));
      window.clearTimeout(timer);
    };
    events.forEach((event) =>
      window.addEventListener(event, stop, { passive: true }),
    );
    const timer = window.setTimeout(stop, 6000);
    return stop;
  }, [section]);
}
