import { useEffect, useState } from "react";

/**
 * The open topic (null: the overview), kept in `?section=`. Topics opened so
 * far stay listed, so their panes can keep their state.
 */
export function useSection(initial?: string) {
  const [topic, setTopic] = useState<string | null>(initial ?? null);
  const [visited, setVisited] = useState<string[]>(initial ? [initial] : []);
  const [openings, setOpenings] = useState(0);
  useScrollToDetails();

  function choose(key: string | null) {
    setTopic(key);
    setOpenings((count) => count + 1);
    if (key)
      setVisited((previous) =>
        previous.includes(key) ? previous : [...previous, key],
      );
    const url = new URL(window.location.href);
    url.hash = "";
    if (key) url.searchParams.set("section", key);
    else url.searchParams.delete("section");
    window.history.replaceState(null, "", url);
  }

  return {
    topic,
    visited,
    choose,
    /** Changes with every choice, also of the topic that is already open. */
    opened: String(openings),
  };
}

/** `?section=…#details` skips the company's heading, also after the loading page. */
function useScrollToDetails() {
  useEffect(() => {
    if (window.location.hash === "#details")
      document.getElementById("details")?.scrollIntoView();
  }, []);
}
