/**
 * Zoom and scroll for the graph canvas: the zoom buttons, fit-to-canvas,
 * centring the root company, and keeping a selected card where it was on
 * screen when the layout around it changes.
 */
import { useLayoutEffect, useRef, type RefObject } from "react";
import { CARD_WIDTH, type OwnershipLayout } from "@shared/lib/network-layout";
import {
  clampZoom,
  fitZoom,
  restoredScroll,
  scrollCentredOn,
  selectionAnchor,
  viewCentre,
  ZOOM_STEP,
  type Point,
} from "@shared/lib/network-camera";

export function useNetworkCamera({
  canvasRef,
  layout,
  root,
  zoom,
  setZoom,
}: {
  canvasRef: RefObject<HTMLDivElement | null>;
  layout: OwnershipLayout | null;
  root: string;
  zoom: number;
  setZoom: (zoom: number) => void;
}) {
  // Card to keep in place across the next layout, and its on-screen position.
  const anchor = useRef<(Point & { id: string }) | null>(null);
  // The committed zoom, for callers that resume after an await.
  const committedZoom = useRef(zoom);
  useLayoutEffect(() => {
    committedZoom.current = zoom;
  }, [zoom]);

  // Runs for new layouts only; it reads the zoom committed with that layout.
  useLayoutEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !layout) return;
    const held = anchor.current;
    const card = layout.coords.get(held?.id || root);
    if (!card) return;
    const scroll = restoredScroll(card, zoom, held, canvas);
    canvas.scrollLeft = scroll.left;
    canvas.scrollTop = scroll.top;
    anchor.current = null;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [layout, root]);

  /** Zooms about the middle of the canvas. */
  const scaleTo = (scale: number) => {
    const canvas = canvasRef.current;
    const next = clampZoom(scale);
    if (!canvas) return;
    const centre = viewCentre(canvas, zoom);
    setZoom(next);
    requestAnimationFrame(() =>
      canvas.scrollTo(scrollCentredOn(centre, next, canvas)),
    );
  };

  const fit = () => {
    const canvas = canvasRef.current;
    if (!canvas || !layout) return;
    setZoom(fitZoom(layout, canvas));
    requestAnimationFrame(() => canvas.scrollTo({ left: 0, top: 0 }));
  };

  /** Centres the root card at 100%; `cardHeight` is its current height. */
  const centreRoot = (cardHeight: number) => {
    const canvas = canvasRef.current,
      card = layout?.coords.get(root);
    if (!canvas || !card) return;
    setZoom(1);
    requestAnimationFrame(() =>
      canvas.scrollTo(
        scrollCentredOn(
          { x: card.x + CARD_WIDTH / 2, y: card.y + cardHeight / 2 },
          1,
          canvas,
        ),
      ),
    );
  };

  /** Remembers where card `id` is on screen so the next layout keeps it
   * there. `from` is the layout it is in now. Reads the zoom and scroll as
   * they are now, so it may be called after awaiting a layout. */
  const holdInPlace = (
    id: string,
    from: OwnershipLayout,
    cardHeight: number,
  ) => {
    const canvas = canvasRef.current,
      card = from.coords.get(id);
    if (canvas && card)
      anchor.current = {
        id,
        ...selectionAnchor(card, committedZoom.current, canvas, cardHeight),
      };
  };

  return {
    scaleTo,
    zoomIn: () => scaleTo(zoom * ZOOM_STEP),
    zoomOut: () => scaleTo(zoom / ZOOM_STEP),
    fit,
    centreRoot,
    holdInPlace,
    /** The zoom on screen now, not the one this render closed over. */
    currentZoom: () => committedZoom.current,
  };
}
