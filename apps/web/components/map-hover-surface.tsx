"use client";
import {
  useRef,
  useState,
  useLayoutEffect,
  useEffect,
  type FocusEvent,
  type HTMLAttributes,
  type PointerEvent,
} from "react";

type Box = { left: number; top: number; width: number; height: number };

/** An item's box in the scrolling host's content coordinates. */
function boxWithin(item: Element, host: HTMLElement): Box {
  const r = item.getBoundingClientRect(),
    p = host.getBoundingClientRect();
  return {
    left: r.left - p.left + host.scrollLeft,
    top: r.top - p.top + host.scrollTop,
    width: r.width,
    height: r.height,
  };
}

/**
 * One moving highlight without rerendering the map when the pointer moves.
 *
 * `hover={false}` keeps only the sliding selection, so an enclosing surface can carry
 * one hover highlight across several rows. `hideOffItems` fades the highlight out over
 * anything that is neither an item nor the row holding it; it stays where it was, so the
 * next item it reaches slides in from there.
 */
export default function MapHoverSurface({
  children,
  className = "",
  selectionKey,
  itemSelector = "button:not(:disabled), label, a",
  hover = true,
  hideOffItems = false,
  ...props
}: HTMLAttributes<HTMLDivElement> & {
  selectionKey?: string;
  itemSelector?: string;
  hover?: boolean;
  hideOffItems?: boolean;
}) {
  const root = useRef<HTMLDivElement>(null);
  const active = useRef<Element | null>(null);
  const [highlight, setHighlight] = useState<Box | null>(null);
  const [shown, setShown] = useState(false);
  const [selection, setSelection] = useState<Box | null>(null);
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
      if (!item) setShown(false);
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
      if (item && host.contains(item)) setHighlight(boxWithin(item, host));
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
      target.closest("[data-hover-owner]") !== host
    ) {
      clear();
      return;
    }
    const item =
      target instanceof Element ? target.closest(itemSelector) : null;
    if (!item || !host.contains(item)) {
      const row =
        target === host ||
        (target instanceof Element &&
          [...target.children].some((child) => child.matches(itemSelector)));
      if (hideOffItems && !row) clear();
      return;
    }
    if (item === active.current) return;
    active.current = item;
    setHighlight(boxWithin(item, host));
    setShown(true);
  }
  function clear() {
    active.current = null;
    setShown(false);
  }
  return (
    <div
      {...props}
      ref={root}
      className={`${className} map-hover-surface`}
      data-sliding-selection={selectionKey !== undefined || undefined}
      data-hover-owner={hover || undefined}
      {...(hover && {
        onPointerOver: (event: PointerEvent<HTMLDivElement>) => {
          if (event.pointerType !== "touch") move(event.target);
        },
        onPointerLeave: clear,
        onFocus: (event: FocusEvent<HTMLDivElement>) => move(event.target),
        onBlur: (event: FocusEvent<HTMLDivElement>) => {
          if (!event.currentTarget.contains(event.relatedTarget)) clear();
        },
      })}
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
            opacity: shown ? 1 : 0,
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
