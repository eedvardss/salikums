"use client";
import { useRef, useState, type HTMLAttributes } from "react";

/** One moving highlight without rerendering the map when the pointer moves. */
export default function MapHoverSurface({ children, className = "", ...props }: HTMLAttributes<HTMLDivElement>) {
  const root = useRef<HTMLDivElement>(null);
  const active = useRef<Element | null>(null);
  const [highlight, setHighlight] = useState<{ left: number; top: number; width: number; height: number } | null>(null);
  function move(target: EventTarget | null) {
    const host = root.current;
    const item = target instanceof Element ? target.closest('button, label, a') : null;
    if (!host || !item || !host.contains(item) || item === active.current) return;
    active.current = item;
    const r = item.getBoundingClientRect(), p = host.getBoundingClientRect();
    setHighlight({ left: r.left - p.left + host.scrollLeft, top: r.top - p.top + host.scrollTop, width: r.width, height: r.height });
  }
  function clear() { active.current = null; setHighlight(null); }
  return <div {...props} ref={root} className={`${className} map-hover-surface`}
    onPointerOver={event => { if (event.pointerType !== "touch") move(event.target); }}
    onPointerLeave={clear} onFocus={event => move(event.target)}
    onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) clear(); }}>
    {highlight && <span aria-hidden="true" className="map-moving-highlight" style={{ width: highlight.width, height: highlight.height, transform: `translate(${highlight.left}px, ${highlight.top}px)` }} />}
    {children}
  </div>;
}
