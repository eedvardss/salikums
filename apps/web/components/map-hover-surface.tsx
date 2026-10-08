"use client";
import {
  useRef,
  useState,
  useLayoutEffect,
  useEffect,
  type HTMLAttributes,
} from "react";

/** One moving highlight without rerendering the map when the pointer moves. */
export default function MapHoverSurface({
  children,
  className = "",
  selectionKey,
  itemSelector = "button, label, a",
  ...props
}: HTMLAttributes<HTMLDivElement> & {
  selectionKey?: string;
  itemSelector?: string;
}) {
  const root = useRef<HTMLDivElement>(null);
  const active = useRef<Element | null>(null);
  const [highlight, setHighlight] = useState<{
    left: number;
    top: number;
    width: number;
    height: number;
  } | null>(null);
  const [selection, setSelection] = useState<{
    left: number;
    top: number;
    width: number;
    height: number;
  } | null>(null);
  const [selectionVisible, setSelectionVisible] = useState(false);
  useLayoutEffect(() => {
    if (selectionKey === undefined) return;
    const host = root.current;
    if (!host) return;
    function measure() {
      const item = host!.querySelector<HTMLElement>(
        ':scope > button[aria-pressed="true"], :scope > button[aria-expanded="true"]',
      );
      setSelectionVisible(!!item && item.offsetWidth > 0);
      // A closed tool must not retain the hover fill that made it look selected.
      if (!item) setHighlight(null);
      if (!item || !item.offsetWidth) return;
      setSelection({
        left: item.offsetLeft,
        top: item.offsetTop,
        width: item.offsetWidth,
        height: item.offsetHeight,
      });
    }
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(host);
    for (const child of host.children)
      if (child.tagName === "BUTTON") observer.observe(child);
    return () => observer.disconnect();
  }, [selectionKey]);
  // Reposition after a disclosure opens, content arrives, or the viewport changes.
  useEffect(() => {
    const host = root.current;
    if (!host) return;
    const measure = () => {
      const item = active.current;
      if (!item || !host.contains(item)) return;
      const r = item.getBoundingClientRect(),
        p = host.getBoundingClientRect();
      setHighlight({
        left: r.left - p.left + host.scrollLeft,
        top: r.top - p.top + host.scrollTop,
        width: r.width,
        height: r.height,
      });
    };
    const observer = new ResizeObserver(measure);
    observer.observe(host);
    host.addEventListener("toggle", measure, true);
    return () => {
      observer.disconnect();
      host.removeEventListener("toggle", measure, true);
    };
  }, []);
  function move(target: EventTarget | null) {
    const host = root.current;
    if (!host) return;
    // Nested controls own their hover; do not carry a wider row into them.
    if (
      target instanceof Element &&
      target.closest(".map-hover-surface") !== host
    ) {
      clear();
      return;
    }
    const item =
      target instanceof Element ? target.closest(itemSelector) : null;
    if (!item || !host.contains(item) || item === active.current) return;
    active.current = item;
    const r = item.getBoundingClientRect(),
      p = host.getBoundingClientRect();
    setHighlight({
      left: r.left - p.left + host.scrollLeft,
      top: r.top - p.top + host.scrollTop,
      width: r.width,
      height: r.height,
    });
  }
  function clear() {
    active.current = null;
    setHighlight(null);
  }
  return (
    <div
      {...props}
      ref={root}
      className={`${className} map-hover-surface`}
      data-sliding-selection={selectionKey !== undefined || undefined}
      onPointerOver={(event) => {
        if (event.pointerType !== "touch") move(event.target);
      }}
      onPointerLeave={clear}
      onFocus={(event) => move(event.target)}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) clear();
      }}
    >
      {selection && (
        <span
          aria-hidden="true"
          className="map-selection-highlight"
          style={{
            opacity: selectionVisible ? 1 : 0,
            width: selection.width,
            height: selection.height,
            transform: `translate(${selection.left}px, ${selection.top}px)`,
          }}
        />
      )}
      {highlight && (
        <span
          aria-hidden="true"
          className="map-moving-highlight"
          style={{
            width: highlight.width,
            height: highlight.height,
            transform: `translate(${highlight.left}px, ${highlight.top}px)`,
          }}
        />
      )}
      {children}
    </div>
  );
}
