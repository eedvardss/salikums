"use client";

import { useLayoutEffect, useRef, useState, type ReactNode } from "react";

/**
 * One highlight that glides to the active row (pointer or arrow keys), the
 * way the map panels move theirs, instead of each row lighting up on its own.
 */
export default function SlidingHighlight({
  activeId,
  children,
}: {
  activeId: string | null;
  children: ReactNode;
}) {
  const list = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState<{ top: number; height: number } | null>(null);
  const [shown, setShown] = useState(false);
  // Appearing places the highlight directly; only moves between rows glide.
  const [gliding, setGliding] = useState(false);
  useLayoutEffect(() => {
    const host = list.current;
    if (!host) return;
    const measure = () => {
      const row = activeId ? document.getElementById(activeId) : null;
      if (row && host.contains(row))
        setBox({ top: row.offsetTop, height: row.offsetHeight });
      setShown(!!row);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(host);
    return () => observer.disconnect();
  }, [activeId]);
  useLayoutEffect(() => {
    if (!shown) return setGliding(false);
    const frame = requestAnimationFrame(() => setGliding(true));
    return () => cancelAnimationFrame(frame);
  }, [shown]);
  return (
    <div ref={list} className="fl-list">
      {box && (
        <span
          aria-hidden="true"
          className="fl-highlight"
          data-shown={shown || undefined}
          data-gliding={gliding || undefined}
          style={{
            height: box.height,
            transform: `translateY(${box.top}px)`,
          }}
        />
      )}
      {children}
    </div>
  );
}
