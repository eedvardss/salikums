import { useEffect, useState } from "react";

/**
 * The "more below" arrow under the summary: dismissed for good once the page has
 * scrolled past 48px, or when the visitor follows it or opens a detail tab.
 */
export function useExploreHint() {
  const [dismissed, setDismissed] = useState(false);
  useEffect(() => {
    const dismissOnScroll = () => {
      if (window.scrollY > 48) {
        setDismissed(true);
        window.removeEventListener("scroll", dismissOnScroll);
      }
    };
    dismissOnScroll();
    window.addEventListener("scroll", dismissOnScroll, { passive: true });
    return () => window.removeEventListener("scroll", dismissOnScroll);
  }, []);
  return { dismissed, dismiss: () => setDismissed(true) };
}
