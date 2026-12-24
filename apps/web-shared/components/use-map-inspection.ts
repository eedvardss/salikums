"use client";
import { useRef, useState } from "react";
import type { MapGeoJSONFeature, MapMouseEvent } from "maplibre-gl";
import { inspectMapLayer, MAP_LAYERS } from "@shared/lib/map-catalog";
import {
  forestStandInspection,
  pointInspections,
  summaryAnchor,
  type LayerInspections,
} from "@shared/lib/map-click";
import { settleMapSources } from "@shared/lib/map-loading";
import type { OverlayInspection } from "@shared/lib/map-overlays";
import { vectorLayerIds } from "@shared/lib/map-vector-overlays";

const INSPECT_TIMEOUT_MS = 12000;

export type ClickedFeatures = {
  points: MapGeoJSONFeature[];
  summaries: MapGeoJSONFeature[];
};

/** One request per raster layer at the clicked point (forest stands read from the vector tiles). */
function layerRequests(
  event: MapMouseEvent,
  rasterKinds: string[],
  summaries: MapGeoJSONFeature[],
  vectorOverlays: Set<string>,
  signal: AbortSignal,
) {
  const m = event.target;
  const requests: Record<string, Promise<OverlayInspection>> = {};
  for (const kind of rasterKinds) {
    if (kind === "forestStands" && vectorOverlays.has(kind)) {
      requests[kind] = Promise.resolve(
        forestStandInspection(
          m.queryRenderedFeatures(event.point, {
            layers: vectorLayerIds(kind).filter((id) => !!m.getLayer(id)),
          }),
        ),
      );
      continue;
    }
    const [lng, lat] = summaryAnchor(m, summaries, kind, event.point) ?? [
      event.lngLat.lng,
      event.lngLat.lat,
    ];
    requests[kind] = inspectMapLayer(kind, lng, lat, signal, m.getZoom());
  }
  return requests;
}

/**
 * The records found at a clicked point: the clicked markers first, then each
 * inspectable layer as its answer arrives. A new click cancels the last one.
 */
export function useMapInspection() {
  const [inspected, setInspected] = useState(false);
  const [details, setDetails] = useState<LayerInspections>({});
  const [inspecting, setInspecting] = useState(false);
  const [error, setError] = useState("");
  const request = useRef<AbortController | null>(null);

  function clear() {
    request.current?.abort();
    request.current = null;
    setInspected(false);
    setDetails({});
    setInspecting(false);
    setError("");
  }

  async function inspect(
    event: MapMouseEvent,
    rasterKinds: string[],
    clicked: ClickedFeatures,
    vectorOverlays: Set<string>,
  ) {
    const abort = new AbortController();
    request.current = abort;
    setInspecting(true);
    setError("");
    setInspected(clicked.points.length > 0);
    setDetails(pointInspections(clicked.points));
    const timer = setTimeout(() => abort.abort(), INSPECT_TIMEOUT_MS);
    try {
      const requests = layerRequests(
        event,
        rasterKinds,
        clicked.summaries,
        vectorOverlays,
        abort.signal,
      );
      const failed = await settleMapSources(
        requests,
        abort.signal,
        (kind, value) => {
          if (request.current !== abort) return;
          setInspected(true);
          setDetails((previous) => ({ ...previous, [kind]: value }));
        },
      );
      if (request.current === abort && failed.length)
        setError(
          `Neizdevās iegūt datus: ${failed.map((kind) => MAP_LAYERS[kind].label).join(", ")}.`,
        );
    } finally {
      clearTimeout(timer);
      if (request.current === abort) setInspecting(false);
    }
  }

  return {
    inspected,
    details,
    inspecting,
    error,
    /** Something was found, is loading or failed. */
    shown: inspected || inspecting || !!error,
    inspect,
    clear,
    clearDetails: () => setDetails({}),
    /** Abandons the request in flight, as the map goes away; nothing it
     * still settles is shown. */
    cancel: () => {
      request.current?.abort();
      request.current = null;
    },
  };
}
