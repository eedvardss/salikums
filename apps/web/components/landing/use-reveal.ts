import { useEffect, useState } from "react";

const revealCloseMs = 480;

/**
 * Keeps a panel mounted long enough to animate out, and flips `shown` one beat
 * after mounting so the open transition actually runs.
 */
export function useReveal(open: boolean) {
  const [mounted, setMounted] = useState(false);
  const [shown, setShown] = useState(false);
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    if (open) {
      setMounted(true);
      timer = setTimeout(() => setShown(true), 24);
    } else {
      setShown(false);
      timer = setTimeout(() => setMounted(false), revealCloseMs);
    }
    return () => clearTimeout(timer);
  }, [open]);
  return { mounted, shown };
}
