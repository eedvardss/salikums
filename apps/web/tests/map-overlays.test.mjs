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
  assert.match(result.items[0].title, /navigācijas.*tālās ietekmes zona/i);
  assert.deepEqual(
    result.items[0].facts.map((x) => x.value),
    [
      "navigācijas tehniskā līdzekļa aviācijas gaisa kuģu lidojumu drošības nodrošināšanai tālās ietekmes zona",
      "7312070202",
      "Plānojums",
      "15.02.2023.",
      "09.09.2026.",
    ],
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

test("clicks go to the same-origin gateway and service failures remain errors", async (t) => {
  let captured;
  t.mock.method(globalThis, "fetch", async (url, options) => {
    captured = { url: new URL(url, "http://localhost"), options };
    return { ok: true, json: async () => ({ features: [] }) };
  });
  const signal = new AbortController().signal;
  await inspectOverlay("zoning", 24.12, 56.95, signal);
  assert.equal(captured.url.pathname, "/api/v1/map/gateway/zoning/info");
  assert.equal(captured.url.searchParams.get("lng"), "24.12");
  assert.equal(captured.url.searchParams.get("lat"), "56.95");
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
    MAP_OVERLAYS.restrictions.tileUrl ===
      "/api/v1/map/planning/restrictions/{z}/{x}/{y}.png",
  );
  assert.equal(
    MAP_OVERLAYS.restrictions.legendUrl,
    "/api/v1/map/gateway/restrictions/legend.png",
  );
});

test("local and detailed plan tiles and inspections use their own layer kinds", async (t) => {
  const urls = [];
  t.mock.method(globalThis, "fetch", async (url) => {
    urls.push(new URL(url, "http://localhost"));
    return { ok: true, json: async () => ({ features: [] }) };
  });
  for (const kind of ["localPlans", "detailedPlans"]) {
    await inspectOverlay(kind, 24.12, 56.95, new AbortController().signal);
    // The document-type filter is applied server-side (atlas.maps.context.gateway).
    assert.equal(urls.at(-1).pathname, `/api/v1/map/gateway/${kind}/info`);
    assert.equal(
      MAP_OVERLAYS[kind].tileUrl,
      `/api/v1/map/planning/${kind}/{z}/{x}/{y}.png`,
    );
  }
});

test("planning document details preserve approval dates and construct only official links", () => {
  const result = parseOverlayInspection("localPlans", {
    features: [
      {
        properties: {
          dok_nosaukums: "Lokālplānojums",
          dok_id: 31278,
          apstipr: "2025-02-12Z",
          dok_url: "https://untrusted.example/",
        },
      },
    ],
  });
  assert.equal(result.items[0].title, "Lokālplānojums");
  assert.equal(
    result.items[0].url,
    "https://geolatvija.lv/geo/tapis#document_31278",
  );
  assert.ok(
    result.items[0].facts.some(
      (f) => f.label === "Apstiprināts" && f.value === "12.02.2025.",
    ),
  );
});

test("national planning layers are visible and explain the overview symbols", () => {
  for (const [kind, layer] of Object.entries(MAP_OVERLAYS)) {
    assert.equal(layer.minzoom, 4);
    if (kind === "restrictions")
      assert.match(layer.description, /apgrūtinājuma veidu/);
    else if (kind === "specialConditions")
      assert.match(layer.description, /teritorijas grupu/);
    else if (kind !== "zoning")
      assert.match(layer.description, /vienā slāņa krāsā/);
  }
});

test("restriction codes resolve to the official classification, with document provenance", () => {
  const { items } = parseOverlayInspection("restrictions", {
    features: [
      {
        properties: {
          kods: "7312070202",
          dok_id: 28443,
          piezimes: "15 km",
        },
      },
    ],
  });
  assert.match(items[0].title, /navigācijas.*tālās ietekmes zona/i);
  assert.ok(
    items[0].facts.some(
      (f) =>
        f.label === "Apgrūtinājuma veids" &&
        /tālās ietekmes zona/.test(f.value),
    ),
  );
  assert.equal(items[0].url, "https://geolatvija.lv/geo/tapis#document_28443");
  assert.match(items[0].classificationUrl, /atis-datu-un-kadastra/);
});

test("unknown restriction codes stay explicit and provider descriptions are preserved", () => {
  const unknown = parseOverlayInspection("restrictions", {
    features: [{ properties: { kods: "7999999999" } }],
  }).items[0];
  assert.match(unknown.title, /7999999999/);
  assert.equal(unknown.classificationUrl, undefined);
  const supplied = parseOverlayInspection("restrictions", {
    features: [
      {
        properties: {
          kods: "7999999999",
          nosaukums: "Avota konkrētais nosaukums",
        },
      },
    ],
  }).items[0];
  assert.equal(supplied.title, "Avota konkrētais nosaukums");
  const zoning = parseOverlayInspection("zoning", {
    features: [{ properties: { kods: "7312070202" } }],
  }).items[0];
  assert.ok(!zoning.facts.some((f) => f.label === "Apgrūtinājuma veids"));
});
