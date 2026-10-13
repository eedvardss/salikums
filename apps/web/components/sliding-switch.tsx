"use client";

import { useLayoutEffect, useRef, useState, type ReactNode } from "react";

/**
 * A segmented switch whose selected pill slides to the pressed option, with the
 * same easing as the site navigation's indicator. Children are the option
 * buttons; the pressed one carries aria-pressed="true".
 */
export default function SlidingSwitch({
  label,
  className = "",
  children,
}: {
  label: string;
  className?: string;
  children: ReactNode;
}) {
  const root = useRef<HTMLDivElement>(null);
  const [thumb, setThumb] = useState<{ left: number; width: number } | null>(
    null,
  );
  useLayoutEffect(() => {
    const element = root.current;
    if (!element) return;
    const measure = () => {
      const active = element.querySelector<HTMLElement>(
        'button[aria-pressed="true"]',
      );
      setThumb((current) => {
        if (!active) return null;
        const next = { left: active.offsetLeft, width: active.offsetWidth };
        return current?.left === next.left && current.width === next.width
          ? current
          : next;
      });
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    const mutations = new MutationObserver(measure);
    mutations.observe(element, {
      subtree: true,
      attributes: true,
      attributeFilter: ["aria-pressed"],
    });
    return () => {
      observer.disconnect();
      mutations.disconnect();
    };
  }, []);
  return (
    <div
      ref={root}
      className={`centrs-chart-switch sliding-switch ${className}`}
      role="group"
      aria-label={label}
      data-thumb-ready={!!thumb || undefined}
    >
      {thumb && (
        <span
          className="sliding-switch-thumb"
          aria-hidden="true"
          style={{
            width: thumb.width,
            transform: `translateX(${thumb.left}px)`,
          }}
        />
      )}
      {children}
    </div>
  );
}
