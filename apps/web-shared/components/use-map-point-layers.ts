"use client";
import { useEffect, useRef, useState } from "react";
import type { GeoJSONSource, Map as MapLibreMap } from "maplibre-gl";
import { useSourceRetry } from "./use-map-source-retry";
import { MAP_LAYERS, POINT_LAYER_KINDS } from "@shared/lib/map-catalog";
import {
  isCommunityLayer,
  type CommunityMetadata,
} from "@shared/lib/map-community";
import type { Overlays } from "@shared/lib/map-layer-data";
import { loadMapViewports } from "@shared/lib/map-loading";
import {
  isMobilityLayer,
  type MobilityMetadata,
} from "@shared/lib/map-mobility";
import {
  isParcelLayer,
  type ParcelMetadata,
} from "@shared/lib/map-parcel-lockers";
import type { measureMapReadiness } from "@shared/lib/map-performance";
import { pointLayerSummary } from "@shared/lib/map-point-presentation";
import {
  createMapSnapshotCache,
  createSnapshotPublisher,
} from "@shared/lib/map-snapshots";
import {
  findMapViewport,
  planPropertyViewport,
  rememberMapViewport,
  type MapViewportCache,
} from "@shared/lib/map-viewport";

type PointData = GeoJSON.FeatureCollection & {
  limited?: boolean;
  mode?: string;
  total?: number;
  detailComplete?: boolean;
};
type MapReadiness = ReturnType<typeof measureMapReadiness>;

const NATIONAL_KINDS = POINT_LAYER_KINDS.filter(
  (kind) => MAP_LAYERS[kind].dataScope === "national",
);
const VIEWPORT_KINDS = POINT_LAYER_KINDS.filter(
  (kind) => MAP_LAYERS[kind].dataScope !== "national",
);
const RETRY_INTERVAL_MS = 5000;
const VIEWPORT_TIMEOUT_MS = 8000;

const nationalSnapshots = createMapSnapshotCache<GeoJSON.FeatureCollection>(
  async (url) => {
    const response = await fetch(url, { signal: AbortSignal.timeout(30000) });
    if (!response.ok) throw new Error("Layer snapshot unavailable");
    const data = await response.json();
    if (data.type !== "FeatureCollection" || !Array.isArray(data.features))
      throw new Error("Invalid layer snapshot");
    return data;
  },
);
const publishLayerSnapshot =
  createSnapshotPublisher<GeoJSON.FeatureCollection>();

async function fetchViewportPoints(
  url: string,
  signal: AbortSignal,
): Promise<PointData> {
  const response = await fetch(url, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(VIEWPORT_TIMEOUT_MS)]),
  });
  if (!response.ok) throw new Error("Avots pašlaik neatbild. Mēģinām vēlreiz…");
  const data = await response.json();
  if (data.type !== "FeatureCollection" || !Array.isArray(data.features))
    throw new Error("Avots atgrieza nederīgus datus.");
  return data;
}

/** The line shown under each layer's switch. */
function useKindStatus() {
  const [status, setStatus] = useState<Record<string, string>>({});
  return {
    status,
    setKindStatus: (kind: string, value: string) =>
      setStatus((previous) => ({ ...previous, [kind]: value })),
    clearKindStatus: (kind: string) =>
      setStatus((previous) =>
        previous[kind] ? { ...previous, [kind]: "" } : previous,
      ),
  };
}
type KindStatus = Omit<ReturnType<typeof useKindStatus>, "status">;

/** Provenance that arrives inside the national snapshots, sorted by its reader. */
function useSnapshotMetadata() {
  const [communityMetadata, setCommunityMetadata] = useState<
    Record<string, CommunityMetadata>
  >({});
  const [mobilityMetadata, setMobilityMetadata] = useState<
    Record<string, MobilityMetadata>
  >({});
  const [parcelMetadata, setParcelMetadata] = useState<ParcelMetadata>();
  function publishMetadata(kind: string, data: GeoJSON.FeatureCollection) {
    const { metadata } = data as { metadata?: unknown };
    if (!metadata) return;
    const withKind = <T>(previous: Record<string, T>) =>
      previous[kind] === metadata
        ? previous
        : { ...previous, [kind]: metadata as T };
    if (isCommunityLayer(kind)) setCommunityMetadata(withKind);
    if (isParcelLayer(kind)) setParcelMetadata(metadata as ParcelMetadata);
    if (isMobilityLayer(kind)) setMobilityMetadata(withKind);
  }
  return {
    metadata: { communityMetadata, mobilityMetadata, parcelMetadata },
    publishMetadata,
  };
}

/**
 * National layers are independent of the camera. Turning them off only hides
 * the installed source; movement cannot cancel or restart their initial load.
 */
function useNationalPoints(
  map: MapLibreMap | null,
  overlays: Overlays,
  revision: number,
  retry: () => void,
  { setKindStatus, clearKindStatus }: KindStatus,
) {
  const { metadata, publishMetadata } = useSnapshotMetadata();
  useEffect(() => {
    if (!map) return;
    let disposed = false;
    for (const kind of NATIONAL_KINDS) {
      const { dataUrl } = MAP_LAYERS[kind];
      if (!overlays[kind] || !dataUrl) continue;
      const source = map.getSource<GeoJSONSource>(kind);
      if (!source) continue;
      if (!nationalSnapshots.peek(dataUrl))
        setKindStatus(kind, "Ielādē slāņa datus…");
      void nationalSnapshots
        .load(dataUrl)
        .then((data) => {
          if (disposed) return;
          publishLayerSnapshot(source, data);
          publishMetadata(kind, data);
          clearKindStatus(kind);
        })
        .catch(() => {
          if (disposed) return;
          setKindStatus(kind, "Slāni neizdevās ielādēt. Mēģinām vēlreiz…");
          retry();
        });
    }
    return () => {
      disposed = true;
    };
  }, [map, overlays, revision, retry]);
  return metadata;
}

function planViewport(map: MapLibreMap) {
  const bounds = map.getBounds();
  return planPropertyViewport(
    [bounds.getWest(), bounds.getSouth(), bounds.getEast(), bounds.getNorth()],
    map.getZoom(),
  );
}

/** Viewport layers query the visible area after every move or toggle. */
function useViewportPoints(
  map: MapLibreMap | null,
  overlays: Overlays,
  vectorOverlays: Set<string>,
  viewRevision: number,
  readiness: MapReadiness | null,
  revision: number,
  retry: () => void,
  { setKindStatus, clearKindStatus }: KindStatus,
) {
  const cache = useRef<MapViewportCache<PointData>>(new Map());
  useEffect(() => {
    if (!map) return;
    const abort = new AbortController();
    const finishTiming = readiness?.beginData();
    const cancel = () => {
      abort.abort();
      finishTiming?.();
    };
    const cleanup = () => {
      cancel();
      map.off("movestart", cancel);
    };
    map.on("movestart", cancel);
    // Effects run after moveend or a toggle, so no additional debounce is needed.
    if (map.isMoving()) {
      finishTiming?.();
      return cleanup;
    }

    const plan = planViewport(map);
    const requests: (() => Promise<void>)[] = [];
    let needsRetry = false;
    for (const kind of VIEWPORT_KINDS) {
      const layer = MAP_LAYERS[kind];
      const source = map.getSource<GeoJSONSource>(kind);
      if (!source) continue;
      if (vectorOverlays.has(kind)) {
        clearKindStatus(kind);
        continue;
      }
      if (
        !overlays[kind] ||
        map.getZoom() < layer.minzoom ||
        plan.status !== "ready"
      )
        continue;
      const { queryZoom } = plan;
      const publish = (data: PointData) => {
        if (abort.signal.aborted) return;
        publishLayerSnapshot(source, data);
        setKindStatus(
          kind,
          kind === "heatTariffs" ? "" : pointLayerSummary(data),
        );
      };
      const cached = findMapViewport(
        cache.current,
        kind,
        plan.viewport,
        queryZoom,
      );
      if (cached) {
        publish(cached);
        continue;
      }
      setKindStatus(kind, "Ielādē objektus…");
      const url = `${layer.dataUrl}?${new URLSearchParams({ bbox: plan.query.join(","), limit: "500", zoom: String(queryZoom), v: "3" })}`;
      requests.push(async () => {
        try {
          const data = await fetchViewportPoints(url, abort.signal);
          if (abort.signal.aborted) return;
          rememberMapViewport(
            cache.current,
            kind,
            plan,
            queryZoom,
            data,
            abort.signal,
          );
          publish(data);
        } catch {
          if (abort.signal.aborted) return;
          setKindStatus(kind, "Slāni neizdevās atjaunot. Mēģinām vēlreiz…");
          needsRetry = true;
        }
      });
    }
    void loadMapViewports(requests, abort.signal).finally(() => {
      finishTiming?.();
      // A failing sibling must not repeatedly cancel healthy in-flight loads.
      if (needsRetry && !abort.signal.aborted) retry();
    });
    return cleanup;
  }, [map, overlays, viewRevision, revision, vectorOverlays, readiness, retry]);
}

/**
 * GeoJSON point layers: national snapshots load once and only hide when turned
 * off; viewport layers query the visible area after every move or toggle.
 */
export function usePointLayers(
  map: MapLibreMap | null,
  overlays: Overlays,
  vectorOverlays: Set<string>,
  viewRevision: number,
  readiness: MapReadiness | null,
) {
  const [revision, retry] = useSourceRetry(map, () => false, RETRY_INTERVAL_MS);
  const { status, ...kindStatus } = useKindStatus();
  const metadata = useNationalPoints(
    map,
    overlays,
    revision,
    retry,
    kindStatus,
  );
  useViewportPoints(
    map,
    overlays,
    vectorOverlays,
    viewRevision,
    readiness,
    revision,
    retry,
    kindStatus,
  );
  return { status, ...metadata };
}
