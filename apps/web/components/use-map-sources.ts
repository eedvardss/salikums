"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import type {
  GeoJSONSource,
  Map as MapLibreMap,
  MapMouseEvent,
  RasterTileSource,
  VectorTileSource,
} from "maplibre-gl";
import {
  MAP_LAYERS,
  MAP_LAYER_KINDS,
  POINT_LAYER_KINDS,
} from "@/lib/map-catalog";
import {
  communityLayerIds,
  isCommunityLayer,
  type CommunityMetadata,
} from "@/lib/map-community";
import { loadMapViewports } from "@/lib/map-loading";
import {
  isMeteoLayer,
  meteoLayerIds,
  type MeteoMetadata,
} from "@/lib/map-meteo";
import { isMobilityLayer, type MobilityMetadata } from "@/lib/map-mobility";
import {
  isParcelLayer,
  parcelLayerIds,
  type ParcelMetadata,
} from "@/lib/map-parcel-lockers";
import type { measureMapReadiness } from "@/lib/map-performance";
import { pointLayerSummary } from "@/lib/map-point-presentation";
import { createMapRetry } from "@/lib/map-retry";
import { installVectorCadastre, showCadastre } from "@/lib/map-setup";
import {
  createMapSnapshotCache,
  createSnapshotPublisher,
} from "@/lib/map-snapshots";
import {
  installVectorLayers,
  vectorLayerIds,
  vectorLayers,
  VECTOR_MANIFESTS,
  type VectorLayer,
} from "@/lib/map-vector-overlays";
import {
  installVectorSummaries,
  summaryLayers,
  type VectorSummaryLayer,
} from "@/lib/map-vector-summaries";
import {
  findMapViewport,
  planPropertyViewport,
  rememberMapViewport,
  type MapViewportCache,
} from "@/lib/map-viewport";

type Layers = Partial<Record<string, boolean>>;
type PointData = GeoJSON.FeatureCollection & {
  limited?: boolean;
  mode?: string;
  total?: number;
  detailComplete?: boolean;
};
type MapReadiness = ReturnType<typeof measureMapReadiness>;

const MANIFEST_TIMEOUT_MS = 5000;
const VECTOR_KINDS = new Set(VECTOR_MANIFESTS.flatMap((entry) => entry.kinds));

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

async function fetchManifest(url: string, signal: AbortSignal) {
  const response = await fetch(url, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(MANIFEST_TIMEOUT_MS)]),
  });
  if (!response.ok) throw new Error("Map source unavailable");
  return response.json();
}

/**
 * A revision that advances after a coalesced retry: on failures the hook
 * schedules, on map errors from its own sources, and when the browser is online.
 */
function useSourceRetry(
  map: MapLibreMap | null,
  ownsSource: (sourceId: string) => boolean,
  interval?: number,
) {
  const [revision, setRevision] = useState(0);
  const schedule = useRef(() => {});
  const owns = useRef(ownsSource);
  useEffect(() => {
    if (!map) return;
    const retry = createMapRetry(
      () => setRevision((value) => value + 1),
      interval,
    );
    const failed = (event: object) => {
      const { sourceId } = event as { sourceId?: string };
      if (sourceId && owns.current(sourceId)) retry.schedule();
    };
    schedule.current = retry.schedule;
    map.on("error", failed);
    window.addEventListener("online", retry.schedule);
    return () => {
      retry.dispose();
      schedule.current = () => {};
      map.off("error", failed);
      window.removeEventListener("online", retry.schedule);
    };
  }, [map, interval]);
  return [revision, useCallback(() => schedule.current(), [])] as const;
}

/** Official vector cadastre with hover outlines, or the raster fallback. */
export function useVectorCadastre(
  map: MapLibreMap | null,
  visible: { parcels: boolean; buildings: boolean },
  hover: boolean,
) {
  const [vector, setVector] = useState(false);
  const [checked, setChecked] = useState(false);
  const [revision, retry] = useSourceRetry(
    map,
    (id) => id === "cadastre-vector",
  );
  const latestVisible = useRef(visible);
  latestVisible.current = visible;

  useEffect(() => {
    if (!map) return;
    const abort = new AbortController();
    const useRaster = () => {
      if (!abort.signal.aborted) setVector(false);
    };
    fetchManifest("/api/v1/map/cadastre/vector/manifest", abort.signal)
      .then((manifest) => {
        if (abort.signal.aborted) return;
        if (!manifest?.complete || !manifest.tiles?.length) return useRaster();
        const existing = map.getSource<VectorTileSource>("cadastre-vector");
        if (existing) existing.setTiles(manifest.tiles);
        else installVectorCadastre(map, manifest, latestVisible.current);
        setVector(true);
      })
      .catch(() => {
        useRaster();
        if (!abort.signal.aborted) retry();
      })
      .finally(() => {
        if (!abort.signal.aborted) setChecked(true);
      });
    return () => abort.abort();
  }, [map, revision, retry]);

  useEffect(() => {
    if (map) showCadastre(map, visible, vector, checked);
  }, [map, visible.parcels, visible.buildings, vector, checked]);

  useEffect(() => {
    if (!map || !vector || !hover) return;
    let hovered:
      { layer: "parcels" | "buildings"; id: string | number } | undefined;
    let frame = 0;
    let point: [number, number] | null = null;
    const removeHover = () => {
      if (hovered && map.getSource("cadastre-vector"))
        map.removeFeatureState(
          {
            source: "cadastre-vector",
            sourceLayer: hovered.layer,
            id: hovered.id,
          },
          "parcelHover",
        );
      hovered = undefined;
    };
    const clear = () => {
      cancelAnimationFrame(frame);
      frame = 0;
      point = null;
      removeHover();
      map.getCanvas().style.cursor = "";
    };
    const move = (event: MapMouseEvent) => {
      if (map.isMoving() || map.getZoom() < 13) return clear();
      point = [event.point.x, event.point.y];
      if (frame) return;
      // One hit test per frame, however fast the pointer moves.
      frame = requestAnimationFrame(() => {
        frame = 0;
        if (
          !point ||
          !map.getLayer("cadastre-parcel-hit") ||
          !map.getLayer("cadastre-building-hit")
        )
          return;
        const buildingHit = map.queryRenderedFeatures(point, {
          layers: ["cadastre-building-hit"],
        })[0];
        const parcelHit = buildingHit
          ? undefined
          : map.queryRenderedFeatures(point, {
              layers: ["cadastre-parcel-hit"],
            })[0];
        const id = (buildingHit ?? parcelHit)?.id;
        const layer = buildingHit ? "buildings" : "parcels";
        if (id === hovered?.id && layer === hovered?.layer) return;
        removeHover();
        if (id !== undefined) {
          hovered = { layer, id };
          map.setFeatureState(
            { source: "cadastre-vector", sourceLayer: layer, id },
            { parcelHover: true },
          );
        }
        map.getCanvas().style.cursor = id !== undefined ? "pointer" : "";
      });
    };
    map.on("mousemove", move);
    map.on("movestart", clear);
    map.getCanvas().addEventListener("mouseleave", clear);
    return () => {
      clear();
      map.off("mousemove", move);
      map.off("movestart", clear);
      map.getCanvas().removeEventListener("mouseleave", clear);
    };
  }, [map, vector, hover]);

  return { vector, checked };
}

/**
 * Local vector snapshots replace raster overlays once their manifests confirm a
 * complete source; summary dots stand in for sparse objects at country scale.
 */
export function useVectorOverlays(map: MapLibreMap | null, overlays: Layers) {
  const [installed, setInstalled] = useState<Set<string>>(new Set());
  const [metadata, setMetadata] = useState<Record<string, VectorLayer>>({});
  const [checked, setChecked] = useState<Set<string>>(new Set());
  const [summaryMetadata, setSummaryMetadata] = useState<VectorSummaryLayer[]>(
    [],
  );
  const [summaryKinds, setSummaryKinds] = useState<Set<string>>(new Set());
  const [summaryChecked, setSummaryChecked] = useState(false);
  const [revision, retry] = useSourceRetry(
    map,
    (id) =>
      id.startsWith("overlay-vector-") || id.startsWith("summary-vector-"),
  );
  const summaryRevision = useRef(0);
  const latestOverlays = useRef(overlays);
  latestOverlays.current = overlays;

  useEffect(() => {
    if (!map) return;
    const abort = new AbortController();
    // Each completed source becomes usable independently. A slow/unavailable
    // provider cannot hold the other local snapshots or their raster fallbacks.
    for (const [index, entry] of VECTOR_MANIFESTS.entries()) {
      const publish = (kinds: string[], layers: VectorLayer[] = []) => {
        if (abort.signal.aborted) return;
        setInstalled(
          (previous) =>
            new Set(
              [...previous]
                .filter((kind) => !entry.kinds.includes(kind))
                .concat(kinds),
            ),
        );
        setMetadata((previous) => ({
          ...Object.fromEntries(
            Object.entries(previous).filter(
              ([kind]) => !entry.kinds.includes(kind),
            ),
          ),
          ...Object.fromEntries(layers.map((layer) => [layer.id, layer])),
        }));
      };
      void fetchManifest(entry.url, abort.signal)
        .then((manifest) => {
          if (abort.signal.aborted) return;
          const available = vectorLayers(manifest, entry.kinds).map(
            (layer) => ({
              ...layer,
              attribution:
                layer.attribution ??
                (layer.id === "forestStands"
                  ? "VMD / Meža valsts reģistrs · CC0"
                  : MAP_LAYERS[layer.id].attribution),
            }),
          );
          const kinds = installVectorLayers(
            map,
            available,
            latestOverlays.current,
            `overlay-vector-${index}`,
            revision > 0,
            retry,
          );
          publish(kinds, available);
          if (
            entry.kinds.some((kind) => POINT_LAYER_KINDS.includes(kind)) &&
            (kinds.length < entry.kinds.length || manifest.refreshing === true)
          )
            retry();
        })
        .catch(() => {
          // A failed generation refresh restores the original source instead
          // of leaving the map permanently blank behind a stale vector source.
          publish([]);
          if (!abort.signal.aborted) retry();
        })
        .finally(() => {
          if (!abort.signal.aborted)
            setChecked((previous) => new Set([...previous, ...entry.kinds]));
        });
    }
    return () => abort.abort();
  }, [map, revision, retry]);

  useEffect(() => {
    if (!map) return;
    const abort = new AbortController();
    void fetchManifest("/api/v1/map/vector-summaries/manifest", abort.signal)
      .then((manifest) => {
        if (!abort.signal.aborted) setSummaryMetadata(summaryLayers(manifest));
      })
      .catch(() => {
        if (!abort.signal.aborted) retry();
      })
      .finally(() => {
        if (!abort.signal.aborted) setSummaryChecked(true);
      });
    return () => abort.abort();
  }, [map, revision, retry]);

  useEffect(() => {
    if (!map) return;
    const refresh = revision > summaryRevision.current;
    summaryRevision.current = revision;
    const kinds = installVectorSummaries(
      map,
      summaryMetadata.filter((layer) => layer.id !== "buildings"),
      overlays,
      refresh,
      retry,
    );
    setSummaryKinds(new Set(kinds));
  }, [map, summaryMetadata, overlays, revision, retry]);

  useEffect(() => {
    if (!map) return;
    for (const kind of ["notableTrees", "pollutionHistorical"]) {
      const id = `${kind}-vector-point`;
      const summary = summaryMetadata.find((layer) => layer.id === kind);
      if (map.getLayer(id))
        map.setLayerZoomRange(
          id,
          summaryKinds.has(kind) ? (summary?.replaceNativePointsBelow ?? 4) : 4,
          24,
        );
    }
  }, [map, installed, summaryKinds, summaryMetadata]);

  useEffect(() => {
    if (!map) return;
    const show = (id: string, visible: boolean) => {
      if (map.getLayer(id))
        map.setLayoutProperty(id, "visibility", visible ? "visible" : "none");
    };
    for (const kind of MAP_LAYER_KINDS) {
      // A raster or GeoJSON layer waits for its vector manifest, then yields.
      const fallback =
        !!overlays[kind] &&
        !installed.has(kind) &&
        (!VECTOR_KINDS.has(kind) || checked.has(kind));
      for (const id of [
        ...communityLayerIds(kind),
        ...parcelLayerIds(kind),
        ...(isMeteoLayer(kind) ? meteoLayerIds(kind) : []),
        `${kind}-density`,
        `${kind}-labels`,
      ])
        show(id, fallback);
      for (const id of vectorLayerIds(kind))
        show(id, !!overlays[kind] && installed.has(kind));
    }
  }, [map, overlays, installed, checked]);

  return {
    installed,
    metadata,
    checked: summaryChecked && checked.size === VECTOR_KINDS.size,
  };
}

/** Swap the internet speed tiles between all speeds and slow-only focus. */
export function useInternetSpeedFocus(map: MapLibreMap | null, slow: boolean) {
  const applied = useRef(false);
  useEffect(() => {
    if (!map || applied.current === slow) return;
    const source = map.getSource<RasterTileSource>("internetCoverage");
    if (!source) return;
    source.setTiles([
      `${MAP_LAYERS.internetCoverage.tileUrl}${slow ? "&slow=true" : ""}`,
    ]);
    applied.current = slow;
  }, [map, slow]);
}

/**
 * GeoJSON point layers: national snapshots load once and only hide when turned
 * off; viewport layers query the visible area after every move or toggle.
 */
export function usePointLayers(
  map: MapLibreMap | null,
  overlays: Layers,
  vectorOverlays: Set<string>,
  viewRevision: number,
  readiness: MapReadiness | null,
) {
  const [status, setStatus] = useState<Record<string, string>>({});
  const [communityMetadata, setCommunityMetadata] = useState<
    Record<string, CommunityMetadata>
  >({});
  const [mobilityMetadata, setMobilityMetadata] = useState<
    Record<string, MobilityMetadata>
  >({});
  const [parcelMetadata, setParcelMetadata] = useState<ParcelMetadata>();
  const [meteoMetadata, setMeteoMetadata] = useState<MeteoMetadata>();
  const [revision, retry] = useSourceRetry(map, () => false, 5000);
  const cache = useRef<MapViewportCache<PointData>>(new Map());
  const setKindStatus = (kind: string, value: string) =>
    setStatus((previous) => ({ ...previous, [kind]: value }));
  const clearKindStatus = (kind: string) =>
    setStatus((previous) =>
      previous[kind] ? { ...previous, [kind]: "" } : previous,
    );

  // National layers are independent of the camera. Turning them off only hides
  // the installed source; movement cannot cancel or restart their initial load.
  useEffect(() => {
    if (!map) return;
    let disposed = false;
    for (const kind of POINT_LAYER_KINDS) {
      const layer = MAP_LAYERS[kind];
      if (layer.dataScope !== "national" || !overlays[kind] || !layer.dataUrl)
        continue;
      const source = map.getSource<GeoJSONSource>(kind);
      if (!source) continue;
      if (!nationalSnapshots.peek(layer.dataUrl))
        setKindStatus(kind, "Ielādē slāņa datus…");
      void nationalSnapshots
        .load(layer.dataUrl)
        .then((data) => {
          if (disposed) return;
          publishLayerSnapshot(source, data);
          const metadata = (data as { metadata?: MobilityMetadata }).metadata;
          if (isCommunityLayer(kind) && metadata)
            setCommunityMetadata((previous) =>
              previous[kind] === metadata
                ? previous
                : { ...previous, [kind]: metadata as CommunityMetadata },
            );
          if (isParcelLayer(kind) && metadata)
            setParcelMetadata(metadata as unknown as ParcelMetadata);
          if (isMeteoLayer(kind) && metadata)
            setMeteoMetadata(metadata as unknown as MeteoMetadata);
          if (isMobilityLayer(kind) && metadata)
            setMobilityMetadata((previous) =>
              previous[kind] === metadata
                ? previous
                : { ...previous, [kind]: metadata },
            );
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

  useEffect(() => {
    if (!map) return;
    const abort = new AbortController();
    const finishTiming = readiness?.beginData();
    const cancel = () => {
      abort.abort();
      finishTiming?.();
    };
    map.on("movestart", cancel);
    // Effects run after moveend or a toggle, so no additional debounce is needed.
    if (map.isMoving()) finishTiming?.();
    else {
      const bounds = map.getBounds();
      const plan = planPropertyViewport(
        [
          bounds.getWest(),
          bounds.getSouth(),
          bounds.getEast(),
          bounds.getNorth(),
        ],
        map.getZoom(),
      );
      const queryZoom =
        plan.status === "ready" ? plan.queryZoom : map.getZoom();
      const jobs: (() => Promise<void>)[] = [];
      let needsRetry = false;
      for (const kind of POINT_LAYER_KINDS) {
        const layer = MAP_LAYERS[kind];
        if (layer.dataScope === "national") continue;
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
        jobs.push(() =>
          fetch(url, {
            signal: AbortSignal.any([abort.signal, AbortSignal.timeout(8000)]),
          })
            .then(async (response) => {
              if (!response.ok)
                throw new Error("Avots pašlaik neatbild. Mēģinām vēlreiz…");
              const data = await response.json();
              if (
                data.type !== "FeatureCollection" ||
                !Array.isArray(data.features)
              )
                throw new Error("Avots atgrieza nederīgus datus.");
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
            })
            .catch(() => {
              if (abort.signal.aborted) return;
              setKindStatus(kind, "Slāni neizdevās atjaunot. Mēģinām vēlreiz…");
              needsRetry = true;
            }),
        );
      }
      void loadMapViewports(jobs, abort.signal).finally(() => {
        finishTiming?.();
        // A failing sibling must not repeatedly cancel healthy in-flight loads.
        if (needsRetry && !abort.signal.aborted) retry();
      });
    }
    return () => {
      cancel();
      map.off("movestart", cancel);
    };
  }, [map, overlays, viewRevision, revision, vectorOverlays, readiness, retry]);

  return {
    status,
    communityMetadata,
    mobilityMetadata,
    parcelMetadata,
    meteoMetadata,
  };
}
