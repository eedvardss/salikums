"use client";
import { useEffect, useRef, useState } from "react";
import type { Map as MapLibreMap } from "maplibre-gl";
import { fetchManifest, useSourceRetry } from "./use-map-source-retry";
import {
  MAP_LAYERS,
  MAP_LAYER_KINDS,
  POINT_LAYER_KINDS,
} from "@shared/lib/map-catalog";
import { communityLayerIds } from "@shared/lib/map-community";
import type { Overlays } from "@shared/lib/map-layer-data";
import { parcelLayerIds } from "@shared/lib/map-parcel-lockers";
import {
  installVectorLayers,
  vectorLayerIds,
  vectorLayers,
  VECTOR_MANIFESTS,
  type VectorLayer,
} from "@shared/lib/map-vector-overlays";
import {
  installVectorSummaries,
  summaryLayers,
  type VectorSummaryLayer,
} from "@shared/lib/map-vector-summaries";

const VECTOR_KINDS = new Set(VECTOR_MANIFESTS.flatMap((entry) => entry.kinds));

/** The manifest's complete layers, each with an attribution. */
const attributedLayers = (manifest: unknown, kinds: readonly string[]) =>
  vectorLayers(manifest, kinds).map((layer) => ({
    ...layer,
    attribution:
      layer.attribution ??
      (layer.id === "forestStands"
        ? "VMD / Meža valsts reģistrs · CC0"
        : MAP_LAYERS[layer.id].attribution),
  }));

/** Installs every overlay whose manifest confirms a complete local snapshot. */
function useVectorManifests(
  map: MapLibreMap | null,
  overlays: Overlays,
  revision: number,
  retry: () => void,
) {
  const [installed, setInstalled] = useState<Set<string>>(new Set());
  const [metadata, setMetadata] = useState<Record<string, VectorLayer>>({});
  const [checked, setChecked] = useState<Set<string>>(new Set());
  const latestOverlays = useRef(overlays);
  latestOverlays.current = overlays;

  useEffect(() => {
    if (!map) return;
    const abort = new AbortController();
    // Each completed source becomes usable independently. A slow/unavailable
    // provider cannot hold the other local snapshots or their raster fallbacks.
    for (const [index, { url, kinds }] of VECTOR_MANIFESTS.entries()) {
      /** Replace what this manifest contributed before. */
      const publish = (
        installedKinds: string[],
        layers: VectorLayer[] = [],
      ) => {
        if (abort.signal.aborted) return;
        const fromOthers = (kind: string) => !kinds.includes(kind);
        setInstalled(
          (previous) =>
            new Set([...previous].filter(fromOthers).concat(installedKinds)),
        );
        setMetadata((previous) => ({
          ...Object.fromEntries(
            Object.entries(previous).filter(([kind]) => fromOthers(kind)),
          ),
          ...Object.fromEntries(layers.map((layer) => [layer.id, layer])),
        }));
      };
      void fetchManifest(url, abort.signal)
        .then((manifest) => {
          if (abort.signal.aborted) return;
          const available = attributedLayers(manifest, kinds);
          const installedKinds = installVectorLayers(
            map,
            available,
            latestOverlays.current,
            `overlay-vector-${index}`,
            revision > 0,
            retry,
          );
          publish(installedKinds, available);
          if (
            kinds.some((kind) => POINT_LAYER_KINDS.includes(kind)) &&
            (installedKinds.length < kinds.length ||
              manifest.refreshing === true)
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
            setChecked((previous) => new Set([...previous, ...kinds]));
        });
    }
    return () => abort.abort();
  }, [map, revision, retry]);

  return { installed, metadata, checked };
}

/** Summary dots standing in for sparse objects at country scale. */
function useVectorSummaries(
  map: MapLibreMap | null,
  overlays: Overlays,
  installedOverlays: Set<string>,
  revision: number,
  retry: () => void,
) {
  const [layers, setLayers] = useState<VectorSummaryLayer[]>([]);
  const [installed, setInstalled] = useState<Set<string>>(new Set());
  const [checked, setChecked] = useState(false);
  const installedRevision = useRef(0);

  useEffect(() => {
    if (!map) return;
    const abort = new AbortController();
    void fetchManifest("/api/v1/map/vector-summaries/manifest", abort.signal)
      .then((manifest) => {
        if (!abort.signal.aborted) setLayers(summaryLayers(manifest));
      })
      .catch(() => {
        if (!abort.signal.aborted) retry();
      })
      .finally(() => {
        if (!abort.signal.aborted) setChecked(true);
      });
    return () => abort.abort();
  }, [map, revision, retry]);

  useEffect(() => {
    if (!map) return;
    const refresh = revision > installedRevision.current;
    installedRevision.current = revision;
    const kinds = installVectorSummaries(
      map,
      layers.filter((layer) => layer.id !== "buildings"),
      overlays,
      refresh,
      retry,
    );
    setInstalled(new Set(kinds));
  }, [map, layers, overlays, revision, retry]);

  // The overlay's own points start where its summary dots end.
  useEffect(() => {
    if (!map) return;
    for (const kind of ["notableTrees", "pollutionHistorical"]) {
      const id = `${kind}-vector-point`;
      const summary = layers.find((layer) => layer.id === kind);
      if (map.getLayer(id))
        map.setLayerZoomRange(
          id,
          installed.has(kind) ? (summary?.replaceNativePointsBelow ?? 4) : 4,
          24,
        );
    }
  }, [map, installedOverlays, installed, layers]);

  return { checked };
}

/**
 * Local vector snapshots replace raster overlays once their manifests confirm a
 * complete source; summary dots stand in for sparse objects at country scale.
 */
export function useVectorOverlays(map: MapLibreMap | null, overlays: Overlays) {
  const [revision, retry] = useSourceRetry(
    map,
    (id) =>
      id.startsWith("overlay-vector-") || id.startsWith("summary-vector-"),
  );
  const { installed, metadata, checked } = useVectorManifests(
    map,
    overlays,
    revision,
    retry,
  );
  const summaries = useVectorSummaries(
    map,
    overlays,
    installed,
    revision,
    retry,
  );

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
    checked: summaries.checked && checked.size === VECTOR_KINDS.size,
  };
}
