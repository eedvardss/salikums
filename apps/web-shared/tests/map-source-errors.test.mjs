import { test } from "node:test";
import assert from "node:assert/strict";
import { sourceErrorNotice } from "../lib/map-source-errors.ts";

const layers = { zoning: { label: "Zonējums" } };

test("photo, catalogue and cadastre failures raise a layer notice", () => {
  assert.equal(sourceErrorNotice("photo-map", layers).scope, "layer");
  assert.deepEqual(sourceErrorNotice("zoning", layers), {
    scope: "layer",
    message: "Zonējums: slāni neizdevās pilnībā ielādēt.",
  });
  for (const id of ["parcels", "buildings"])
    assert.deepEqual(sourceErrorNotice(id, layers), {
      scope: "layer",
      message: "VZD slāni neizdevās pilnībā ielādēt.",
    });
});

test("an error without a source is the base map failing", () => {
  assert.equal(sourceErrorNotice(undefined, layers).scope, "map");
  assert.equal(sourceErrorNotice("", layers).scope, "map");
});

test("other sources stay quiet, inherited keys are not layers", () => {
  assert.equal(sourceErrorNotice("hover-object", layers), null);
  assert.equal(sourceErrorNotice("toString", layers), null);
});
