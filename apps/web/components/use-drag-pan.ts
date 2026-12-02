/**
 * Click-and-drag panning for a scrollable element. Drags that start on a
 * control or inside an opened card are left alone.
 */
import { useRef, type MouseEvent } from "react";

const INTERACTIVE = "button,a,summary,.ownership-inline";

export function useDragPan() {
  const drag = useRef<{
    x: number;
    y: number;
    left: number;
    top: number;
  } | null>(null);
  const stop = (e: MouseEvent<HTMLElement>) => {
    drag.current = null;
    delete e.currentTarget.dataset.dragging;
  };
  return {
    onMouseDown: (e: MouseEvent<HTMLElement>) => {
      if (e.button !== 0 || (e.target as HTMLElement).closest(INTERACTIVE))
        return;
      const canvas = e.currentTarget;
      drag.current = {
        x: e.clientX,
        y: e.clientY,
        left: canvas.scrollLeft,
        top: canvas.scrollTop,
      };
      e.preventDefault();
      canvas.dataset.dragging = "true";
    },
    onMouseMove: (e: MouseEvent<HTMLElement>) => {
      if (drag.current) {
        e.currentTarget.scrollLeft =
          drag.current.left - (e.clientX - drag.current.x);
        e.currentTarget.scrollTop =
          drag.current.top - (e.clientY - drag.current.y);
      }
    },
    onMouseUp: stop,
    onMouseLeave: stop,
  };
}
