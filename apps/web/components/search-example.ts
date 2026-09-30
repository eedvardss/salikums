"use client";

import { useEffect, useState } from "react";

const companyExamples = ["KPMG", "Paraugenergo", "40103900008"];

// Hints stay separate from the query: they never submit or fetch results.
export function useSearchExample(
  enabled: boolean,
  examples: readonly string[] = companyExamples,
) {
  const [example, setExample] = useState("");

  useEffect(() => {
    if (!enabled) return;
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let timer: ReturnType<typeof setTimeout>;
    let index = 0;
    let length = 0;
    let deleting = false;

    function type() {
      const word = examples[index];
      length += deleting ? -1 : 1;
      setExample(word.slice(0, length));
      let delay = deleting ? 55 : 95 + Math.random() * 90;
      if (!deleting && length === word.length) {
        deleting = true;
        delay = 2200;
      } else if (deleting && length === 0) {
        deleting = false;
        index = (index + 1) % examples.length;
        delay = 450;
      }
      timer = setTimeout(type, delay);
    }

    function restart() {
      clearTimeout(timer);
      setExample(motion.matches ? examples[0] : "");
      index = 0;
      length = 0;
      deleting = false;
      if (!motion.matches && !document.hidden) timer = setTimeout(type, 180);
    }

    restart();
    motion.addEventListener("change", restart);
    document.addEventListener("visibilitychange", restart);
    return () => {
      clearTimeout(timer);
      motion.removeEventListener("change", restart);
      document.removeEventListener("visibilitychange", restart);
    };
  }, [enabled, examples]);

  return enabled ? example : null;
}
