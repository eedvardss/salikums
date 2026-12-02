import { useEffect, useLayoutEffect, useRef, useState } from "react";

/**
 * The detail tab that is open, the tabs opened so far (their panels stay mounted,
 * so returning to a tab keeps its state) and `chooseTopic`, which also records the
 * tab in the URL (`?section=`). With `reveal` the details are scrolled into view and
 * focused, and `onReveal` runs; otherwise the tab bar keeps its place on screen.
 */
export function useTopicTabs(initialSection: string, onReveal: () => void) {
  // The tab bar, and its viewport top while a newly chosen panel replaces the old one.
  const topicsRef = useRef<HTMLElement>(null);
  const switchAnchor = useRef<number | null>(null);
  const [topic, setTopic] = useState(initialSection),
    [visited, setVisited] = useState<string[]>([initialSection]);
  const visit = (key: string) =>
    setVisited((current) =>
      current.includes(key) ? current : [...current, key],
    );
  // Apply a new server-provided section only once: effects re-run when React
  // reconnects this subtree, which must not undo a tab the visitor chose.
  const appliedSection = useRef(initialSection);
  useEffect(() => {
    if (appliedSection.current !== initialSection) {
      appliedSection.current = initialSection;
      setTopic(initialSection);
      visit(initialSection);
    }
  }, [initialSection]);
  // After a tab switch keep the tab bar where it was on screen.
  useLayoutEffect(() => {
    const anchor = switchAnchor.current;
    switchAnchor.current = null;
    const nav = topicsRef.current;
    if (anchor === null || !nav) return;
    const delta = nav.getBoundingClientRect().top - anchor;
    if (Math.abs(delta) > 1) window.scrollBy(0, delta);
  }, [topic]);
  const chooseTopic = (key: string, reveal = false) => {
    const nav = topicsRef.current;
    if (!reveal && nav && key !== topic)
      switchAnchor.current = nav.getBoundingClientRect().top;
    setTopic(key);
    visit(key);
    const url = new URL(window.location.href);
    url.searchParams.set("section", key);
    if (reveal) url.hash = "details";
    window.history.replaceState(null, "", url);
    if (reveal) {
      onReveal();
      requestAnimationFrame(() => {
        document.getElementById(`tab-${key}`)?.scrollIntoView({
          block: "nearest",
          inline: "nearest",
          behavior: "instant",
        });
        const details = document.getElementById("details");
        details?.focus({ preventScroll: true });
        details?.scrollIntoView({ block: "start", behavior: "instant" });
      });
    }
  };
  return { topic, visited, chooseTopic, topicsRef };
}
