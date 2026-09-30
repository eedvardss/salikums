import { test } from "node:test";
import assert from "node:assert/strict";
import {
  MAP_OVERLAYS,
  inspectOverlay,
  parseOverlayInspection,
} from "../lib/map-overlays.ts";

test("planning facts retain source dates and omit unrelated provider person fields", () => {
  const result = parseOverlayInspection("restrictions", {
    features: [
      {
        id: "restriction.1",
        properties: {
          veids: "Aizsargjosla",
          kods: "7312070202",
          dok_nos: "Plānojums",
          dok_datums_no: "2023-02-15Z",
          ped_izmain: "2026-09-09T11:54:24Z",
          ds_pers_k: "must not render",
          ds_vards: "must not render",
          plat_kvm: 174114864,
        },
      },
    ],
  });
  assert.equal(result.items[0].title, "Aizsargjosla");
  assert.deepEqual(
    result.items[0].facts.map((x) => x.value),
    ["7312070202", "Plānojums", "15.02.2023.", "09.09.2026."],
  );
  assert.equal(result.limited, false);
});

test("overlapping results are retained with an explicit display limit", () => {
  const features = Array.from({ length: 7 }, (_, i) => ({
    id: `area.${i}`,
    properties: { nosaukums: `Teritorija ${i}` },
  }));
  const result = parseOverlayInspection("specialConditions", { features });
  assert.equal(result.items.length, 6);
  assert.equal(result.limited, true);
  assert.deepEqual(parseOverlayInspection("zoning", { features: [] }), {
    items: [],
    limited: false,
  });
  assert.throws(() =>
    parseOverlayInspection("zoning", { error: "unavailable" }),
  );
  assert.throws(() => parseOverlayInspection("zoning", { features: [null] }));
});

test("clicks are bounded in the verified CRS and service failures remain errors", async (t) => {
  let captured;
  t.mock.method(globalThis, "fetch", async (url, options) => {
    captured = { url: new URL(url), options };
    return { ok: true, json: async () => ({ features: [] }) };
  });
  const signal = new AbortController().signal;
  await inspectOverlay("zoning", 24.12, 56.95, signal);
  assert.equal(captured.url.searchParams.get("SRS"), "EPSG:900913");
  assert.equal(captured.url.searchParams.get("FEATURE_COUNT"), "7");
  assert.equal(
    captured.url.searchParams.get("QUERY_LAYERS"),
    "funkcionalais_zonejums",
  );
  const bbox = captured.url.searchParams.get("BBOX").split(",").map(Number);
  assert.equal(bbox[2] - bbox[0], 64);
  assert.equal(captured.options.signal, signal);
  globalThis.fetch = async () => ({ ok: false });
  await assert.rejects(
    inspectOverlay("restrictions", 24.12, 56.95, signal),
    /nav pieejami/,
  );
  await assert.rejects(
    inspectOverlay("zoning", NaN, 90, signal),
    /koordinātas/,
  );
  assert.ok(
    MAP_OVERLAYS.restrictions.tileUrl.includes("BBOX={bbox-epsg-3857}"),
  );
});
