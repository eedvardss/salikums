import type { RefObject } from "react";
import { tabKeyTarget } from "@shared/lib/tablist";

/** The detail tab bar: one tab per topic, with arrow, Home and End keys between tabs. */
export function TopicTabs({
  topics,
  topic,
  onChoose,
  navRef,
}: {
  topics: [string, string][];
  topic: string;
  onChoose: (key: string) => void;
  navRef: RefObject<HTMLElement | null>;
}) {
  return (
    <nav
      ref={navRef}
      className="centrs-topics"
      aria-label="Uzņēmuma dati"
      role="tablist"
    >
      {topics.map(([key, label]) => (
        <button
          key={key}
          role="tab"
          id={`tab-${key}`}
          aria-selected={topic === key}
          aria-controls={`panel-${key}`}
          tabIndex={topic === key ? 0 : -1}
          onClick={() => onChoose(key)}
          onKeyDown={(e) => {
            const next = tabKeyTarget(
              e.key,
              topics.findIndex((t) => t[0] === key),
              topics.length,
            );
            if (next === null) return;
            e.preventDefault();
            onChoose(topics[next][0]);
            document.getElementById(`tab-${topics[next][0]}`)?.focus();
          }}
        >
          {label}
        </button>
      ))}
    </nav>
  );
}
