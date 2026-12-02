import { test } from "node:test";
import assert from "node:assert/strict";
import { panelOpenAfterToggle, sidebarView } from "../lib/map-sidebar-view.ts";

const closed = { walk: false, layers: false, sources: false, measure: false };
const company = { kind: "company", id: "40003000000" };
const place = { lng: 24.1, lat: 56.9 };

test("tool panels win over a selection, in toolbar priority", () => {
  const all = { walk: true, layers: true, sources: true, measure: true };
  assert.equal(sidebarView(all, company, place), "walk");
  assert.equal(sidebarView({ ...all, walk: false }, company, place), "layers");
  assert.equal(
    sidebarView({ ...closed, sources: true, measure: true }, company, place),
    "sources",
  );
  assert.equal(
    sidebarView({ ...closed, measure: true }, company, place),
    "measure",
  );
});

test("a selection wins over a clicked place, each keyed by identity", () => {
  assert.equal(sidebarView(closed, company, place), "company:40003000000");
  assert.equal(sidebarView(closed, null, place), "place:24.1:56.9");
  assert.equal(sidebarView(closed, null, null), "empty");
});

test("a toolbar toggle closes its panel only when nothing covers it", () => {
  const clear = { search: false, history: false };
  assert.equal(panelOpenAfterToggle(false, clear), true);
  assert.equal(panelOpenAfterToggle(true, clear), false);
  // Open behind search results or the time machine: brought to the front.
  assert.equal(panelOpenAfterToggle(true, { ...clear, search: true }), true);
  assert.equal(panelOpenAfterToggle(true, { ...clear, history: true }), true);
  assert.equal(
    panelOpenAfterToggle(false, { search: true, history: true }),
    true,
  );
});
