"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

// Keep the thumb clear of the card's rounded bottom corner.
const THUMB_INSET_TOP = 4;
const THUMB_INSET_BOTTOM = 18;

/**
 * A slim scrollbar drawn over the list at the card's edge, so rows and their
 * highlight use the full width even where the system shows classic
 * scrollbars. Wheel, touch and keyboard scrolling stay native; the thumb can
 * be dragged.
 */
export default function OverlayScrollFrame({
  children,
}: {
  children: ReactNode;
}) {
  const frame = useRef<HTMLDivElement>(null);
  const [thumb, setThumb] = useState<{ top: number; height: number } | null>(
    null,
  );
  const drag = useRef<{ y: number; scrollTop: number } | null>(null);
  const scroller = () =>
    frame.current?.querySelector<HTMLElement>(".fl-scroll") ?? null;
  useEffect(() => {
    const host = scroller();
    if (!host) return;
    const update = () => {
      const { clientHeight, scrollHeight, scrollTop } = host;
      if (scrollHeight <= clientHeight + 1) return setThumb(null);
      const track = clientHeight - THUMB_INSET_TOP - THUMB_INSET_BOTTOM;
      const height = Math.max(32, (track * clientHeight) / scrollHeight);
      setThumb({
        height,
        top:
          THUMB_INSET_TOP +
          (scrollTop / (scrollHeight - clientHeight)) * (track - height),
      });
    };
    update();
    host.addEventListener("scroll", update, { passive: true });
    const observer = new ResizeObserver(update);
    observer.observe(host);
    const content = host.querySelector(".fl-list") ?? host.firstElementChild;
    if (content) observer.observe(content);
    return () => {
      host.removeEventListener("scroll", update);
      observer.disconnect();
    };
  }, []);
  return (
    <div ref={frame} className="fl-scroll-frame">
      {children}
      {thumb && (
        <span
          aria-hidden="true"
          className="fl-thumb"
          style={{
            height: thumb.height,
            transform: `translateY(${thumb.top}px)`,
          }}
          onPointerDown={(event) => {
            const host = scroller();
            if (!host) return;
            event.preventDefault();
            event.currentTarget.setPointerCapture(event.pointerId);
            drag.current = { y: event.clientY, scrollTop: host.scrollTop };
          }}
          onPointerMove={(event) => {
            const host = scroller();
            if (!drag.current || !host || !thumb) return;
            const travel =
              host.clientHeight -
              THUMB_INSET_TOP -
              THUMB_INSET_BOTTOM -
              thumb.height;
            const range = host.scrollHeight - host.clientHeight;
            host.scrollTop =
              drag.current.scrollTop +
              ((event.clientY - drag.current.y) / Math.max(1, travel)) * range;
          }}
          onPointerUp={() => (drag.current = null)}
          onPointerCancel={() => (drag.current = null)}
        />
      )}
    </div>
  );
}
