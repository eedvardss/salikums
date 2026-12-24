/**
 * Geometry for the graph canvas camera: zoom limits, which boxes are on
 * screen, and the scroll offsets that keep a card or point in view as the
 * zoom or layout changes. Graph coordinates are unscaled; scroll is scaled.
 */
import {
  CARD_HEIGHT,
  CARD_WIDTH,
  type OwnershipLayout,
} from "./network-layout.ts";

export const MIN_ZOOM = 0.0002;
export const MAX_ZOOM = 1.6;
export const ZOOM_STEP = 1.25;
/** Below this zoom cards are drawn as plain rectangles. */
export const CARD_ZOOM = 0.3;
/** Selecting a card zooms in at least this far so its details are readable. */
export const SELECTED_MIN_ZOOM = 0.85;
const OFFSCREEN_MARGIN = 100;
const FIT_PADDING = 16;
const EDGE_GAP = 16;
const ANCHOR_MAX_TOP = 120;

export type Point = { x: number; y: number };
export type Box = { x: number; y: number; width: number; height: number };
export type Viewport = {
  left: number;
  top: number;
  width: number;
  height: number;
};
type Canvas = {
  scrollLeft: number;
  scrollTop: number;
  clientWidth: number;
  clientHeight: number;
};

export const clampZoom = (scale: number) =>
  Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, scale));

/** Largest zoom (at most 100%) that fits the whole layout in the canvas. */
export function fitZoom(
  size: { width: number; height: number },
  canvas: Pick<Canvas, "clientWidth" | "clientHeight">,
) {
  return Math.max(
    MIN_ZOOM,
    Math.min(
      1,
      (canvas.clientWidth - FIT_PADDING) / size.width,
      (canvas.clientHeight - FIT_PADDING) / size.height,
    ),
  );
}

/** Whether a graph-space box is within the viewport, with a margin so cards
 * render just before they scroll in. */
export function isOnScreen(box: Box, zoom: number, viewport: Viewport) {
  return (
    (box.x + box.width) * zoom >= viewport.left - OFFSCREEN_MARGIN &&
    box.x * zoom <= viewport.left + viewport.width + OFFSCREEN_MARGIN &&
    (box.y + box.height) * zoom >= viewport.top - OFFSCREEN_MARGIN &&
    box.y * zoom <= viewport.top + viewport.height + OFFSCREEN_MARGIN
  );
}

/** Bounding box of each path, keyed by path key. */
export function pathBounds(paths: OwnershipLayout["paths"]) {
  return new Map(
    paths.map((path) => {
      const xs = path.points.map((p) => p.x),
        ys = path.points.map((p) => p.y);
      const x = Math.min(...xs),
        y = Math.min(...ys);
      return [
        path.key,
        { x, y, width: Math.max(...xs) - x, height: Math.max(...ys) - y },
      ];
    }),
  );
}

/** The graph-space point at the middle of the canvas. */
export function viewCentre(canvas: Canvas, zoom: number): Point {
  return {
    x: (canvas.scrollLeft + canvas.clientWidth / 2) / zoom,
    y: (canvas.scrollTop + canvas.clientHeight / 2) / zoom,
  };
}

/** Scroll offsets that put a graph-space point in the middle of the canvas. */
export function scrollCentredOn(
  point: Point,
  zoom: number,
  canvas: Pick<Canvas, "clientWidth" | "clientHeight">,
) {
  return {
    left: point.x * zoom - canvas.clientWidth / 2,
    top: point.y * zoom - canvas.clientHeight / 2,
  };
}

/** Scroll offsets after a new layout: the card goes back to `anchor` (its
 * on-screen position before), or is centred when there is no anchor. */
export function restoredScroll(
  card: Point,
  zoom: number,
  anchor: Point | null,
  canvas: Pick<Canvas, "clientWidth" | "clientHeight">,
) {
  return {
    left: Math.max(
      0,
      card.x * zoom -
        (anchor?.x ?? (canvas.clientWidth - CARD_WIDTH * zoom) / 2),
    ),
    top: Math.max(
      0,
      card.y * zoom -
        (anchor?.y ?? (canvas.clientHeight - CARD_HEIGHT * zoom) / 2),
    ),
  };
}

/** On-screen position to keep a card at while it is selected and laid out
 * again: where it is now, nudged so the card (at its selected zoom and
 * height) stays inside the canvas and near the top. */
export function selectionAnchor(
  card: Point,
  zoom: number,
  canvas: Canvas,
  cardHeight: number,
): Point {
  const scale = Math.max(SELECTED_MIN_ZOOM, zoom);
  return {
    x: Math.max(
      EDGE_GAP,
      Math.min(
        card.x * zoom - canvas.scrollLeft,
        canvas.clientWidth - CARD_WIDTH * scale - EDGE_GAP,
      ),
    ),
    y: Math.max(
      EDGE_GAP,
      Math.min(
        card.y * zoom - canvas.scrollTop,
        ANCHOR_MAX_TOP,
        canvas.clientHeight - cardHeight * scale - EDGE_GAP,
      ),
    ),
  };
}
