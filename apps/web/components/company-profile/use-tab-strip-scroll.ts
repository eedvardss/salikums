import { useEffect, type RefObject } from "react";

/**
 * Horizontal scrolling of the tab strip: edge fades where more tabs hide, and the
 * chosen tab scrolled into view. `content` re-measures the strip when it changes.
 */
export function useTabStripScroll(
  navRef: RefObject<HTMLElement | null>,
  topic: string,
  content: unknown,
) {
  // The fade width follows the distance left to scroll, so it grows and shrinks
  // with the scroll instead of switching.
  useEffect(() => {
    const nav = navRef.current;
    if (!nav) return;
    const update = () => {
      const rest = nav.scrollWidth - nav.clientWidth - nav.scrollLeft;
      nav.style.setProperty(
        "--fade-start",
        `${Math.min(48, Math.max(0, nav.scrollLeft))}px`,
      );
      nav.style.setProperty(
        "--fade-end",
        `${Math.min(48, Math.max(0, rest))}px`,
      );
    };
    update();
    nav.addEventListener("scroll", update, { passive: true });
    const observer = new ResizeObserver(update);
    observer.observe(nav);
    return () => {
      nav.removeEventListener("scroll", update);
      observer.disconnect();
    };
  }, [navRef, content]);
  useEffect(() => {
    const nav = navRef.current;
    const tab = document.getElementById(`tab-${topic}`);
    if (!nav || !tab) return;
    const left = tab.offsetLeft - 28;
    const right = tab.offsetLeft + tab.offsetWidth + 28 - nav.clientWidth;
    const target =
      left < nav.scrollLeft ? left : right > nav.scrollLeft ? right : null;
    if (target !== null)
      nav.scrollTo({
        left: target,
        behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
          ? "auto"
          : "smooth",
      });
  }, [navRef, topic]);
}
