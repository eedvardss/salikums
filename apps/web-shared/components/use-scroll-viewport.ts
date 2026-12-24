/**
 * The visible scroll window of a canvas element, kept current on scroll and
 * resize. Re-measures when the layout or zoom changes the scrollable extent.
 */
import { useLayoutEffect, useState, type RefObject } from "react";
import type { Viewport } from "@shared/lib/network-camera";

export function useScrollViewport(
  canvasRef: RefObject<HTMLElement | null>,
  layout: unknown,
  zoom: number,
) {
  const [viewport, setViewport] = useState<Viewport>({
    left: 0,
    top: 0,
    width: 1200,
    height: 600,
  });
  useLayoutEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const update = () =>
      setViewport({
        left: canvas.scrollLeft,
        top: canvas.scrollTop,
        width: canvas.clientWidth,
        height: canvas.clientHeight,
      });
    update();
    const observer = new ResizeObserver(update);
    observer.observe(canvas);
    canvas.addEventListener("scroll", update, { passive: true });
    return () => {
      observer.disconnect();
      canvas.removeEventListener("scroll", update);
    };
  }, [canvasRef, layout, zoom]);
  return viewport;
}
