import { test } from "node:test";
import assert from "node:assert/strict";
import { clusterZoomTarget } from "../lib/map-cluster-zoom.ts";

const cluster = (expansionZoom, coordinates = [24.1, 56.95]) => ({
  geometry: { type: "Point", coordinates },
  properties: expansionZoom === undefined ? {} : { expansionZoom },
});

test("no cluster, or a map zoomed in fully, leaves the click alone", () => {
  assert.equal(clusterZoomTarget(null, 10, 20), null);
  assert.equal(clusterZoomTarget(undefined, 10, 20), null);
  assert.equal(clusterZoomTarget(cluster(15), 19.95, 20), null);
  assert.equal(clusterZoomTarget(cluster(15), 20, 20), null);
});

test("a cluster zooms onto its dot, to where it splits", () => {
  assert.deepEqual(clusterZoomTarget(cluster(14, [24, 57]), 10, 20), {
    center: [24, 57],
    zoom: 14,
  });
});

test("the camera always moves at least one level closer", () => {
  assert.equal(clusterZoomTarget(cluster(10.5), 10.2, 20).zoom, 11.2);
});

test("an unknown split zoom goes two whole levels deeper", () => {
  assert.equal(clusterZoomTarget(cluster(undefined), 10.6, 20).zoom, 12);
  assert.equal(clusterZoomTarget(cluster("n/a"), 10.6, 20).zoom, 12);
});

test("the target never passes the map's maximum zoom", () => {
  assert.equal(clusterZoomTarget(cluster(25), 19, 19.5).zoom, 19.5);
});
