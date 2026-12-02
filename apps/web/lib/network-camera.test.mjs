import assert from "node:assert/strict";
import test from "node:test";
import { CARD_HEIGHT, CARD_WIDTH } from "./network-layout.ts";
import {
  clampZoom,
  fitZoom,
  isOnScreen,
  MAX_ZOOM,
  MIN_ZOOM,
  pathBounds,
  restoredScroll,
  scrollCentredOn,
  selectionAnchor,
  viewCentre,
} from "./network-camera.ts";

const canvas = {
  scrollLeft: 0,
  scrollTop: 0,
  clientWidth: 800,
  clientHeight: 400,
};

test("zoom is clamped to its limits and fit never enlarges past 100%", () => {
  assert.equal(clampZoom(5), MAX_ZOOM);
  assert.equal(clampZoom(0), MIN_ZOOM);
  assert.equal(clampZoom(0.5), 0.5);
  assert.equal(fitZoom({ width: 100, height: 100 }, canvas), 1);
  assert.equal(fitZoom({ width: 1568, height: 192 }, canvas), 0.5);
  assert.equal(fitZoom({ width: 1e12, height: 1 }, canvas), MIN_ZOOM);
});

test("on-screen test scales the box and allows a 100px margin", () => {
  const viewport = { left: 1000, top: 0, width: 500, height: 500 };
  const box = (x) => ({ x, y: 0, width: 100, height: 100 });
  assert.equal(isOnScreen(box(800), 1, viewport), true);
  assert.equal(isOnScreen(box(799), 1, viewport), false);
  assert.equal(isOnScreen(box(1600), 1, viewport), true);
  assert.equal(isOnScreen(box(1601), 1, viewport), false);
  assert.equal(isOnScreen(box(1600), 2, viewport), false);
});

test("path bounds enclose every point", () => {
  const bounds = pathBounds([
    {
      key: "k",
      points: [
        { x: 10, y: 50 },
        { x: 40, y: 20 },
        { x: 30, y: 70 },
      ],
    },
  ]);
  assert.deepEqual(bounds.get("k"), { x: 10, y: 20, width: 30, height: 50 });
});

test("zooming about the centre keeps the same graph point in the middle", () => {
  const scrolled = { ...canvas, scrollLeft: 200, scrollTop: 100 };
  const centre = viewCentre(scrolled, 1);
  assert.deepEqual(centre, { x: 600, y: 300 });
  assert.deepEqual(scrollCentredOn(centre, 2, scrolled), {
    left: 800,
    top: 400,
  });
});

test("a new layout restores the anchored position or centres the card", () => {
  const card = { x: 500, y: 300 };
  assert.deepEqual(restoredScroll(card, 1, { x: 100, y: 50 }, canvas), {
    left: 400,
    top: 250,
  });
  assert.deepEqual(restoredScroll(card, 1, null, canvas), {
    left: 500 - (800 - CARD_WIDTH) / 2,
    top: 300 - (400 - CARD_HEIGHT) / 2,
  });
  assert.deepEqual(restoredScroll({ x: 0, y: 0 }, 1, null, canvas), {
    left: 0,
    top: 0,
  });
});

test("selection anchor keeps the opened card inside the canvas, near the top", () => {
  const scrolled = { ...canvas, scrollLeft: 100, scrollTop: 100 };
  assert.deepEqual(selectionAnchor({ x: 300, y: 150 }, 1, scrolled, 100), {
    x: 200,
    y: 50,
  });
  // Far right and low: pulled back by the card width and capped at 120px.
  assert.deepEqual(selectionAnchor({ x: 2000, y: 2000 }, 1, scrolled, 100), {
    x: 800 - CARD_WIDTH - 16,
    y: 120,
  });
  // Left of view: never closer than 16px to the edge; zoom counts as 0.85.
  assert.deepEqual(selectionAnchor({ x: 0, y: 0 }, 0.5, scrolled, 400), {
    x: 16,
    y: 16,
  });
});
