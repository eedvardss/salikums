"use client";

import { useCallback, useEffect, useState } from "react";
import {
  analysePlace,
  type PlaceAnalysis,
  type PlacePoint,
} from "./place-analysis";
import { parsePropertyRisks, type PropertyRisks } from "./map-property-risks";

/**
 * Point checks the property sidebar reads. Noise, floods, pollution, heritage, protected
 * areas and deals are answered by the parcel-based risk rows and the deals section, so
 * they are not asked twice; cases of this exact object come from the construction section.
 */
export const PROPERTY_CHECKS = [
  "zoning",
  "localPlans",
  "detailedPlans",
  "restrictions",
  "specialConditions",
  "riskZones",
  "natureMonuments",
  "notableTrees",
  "newBuildings",
  "reconstruction",
  "demolition",
] as const;

/** The planning point checks of one place; they fill in as answers arrive. */
export function usePlaceChecks(point: PlacePoint) {
  const key = `${point.lng.toFixed(6)},${point.lat.toFixed(6)}`;
  const [analysis, setAnalysis] = useState<PlaceAnalysis | null>(null);
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  useEffect(() => {
    const abort = new AbortController();
    setAnalysis(null);
    void analysePlace(point, abort.signal, setAnalysis, PROPERTY_CHECKS).catch(
      () => {},
    );
    return () => abort.abort();
    // The point object is recreated by the parent; its coordinates identify it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, attempt]);
  return {
    checks: analysis?.checks ?? [],
    finished: analysis?.finished ?? false,
    retry,
  };
}

/** Fixed-threshold signals around one parcel or building from the integrated local layers. */
export function usePropertyRisks(
  point: PlacePoint,
  kind: "parcel" | "building",
  reference: string,
  enabled = true,
) {
  const key = `${kind}/${reference}`;
  const [state, setState] = useState<{
    key: string;
    data?: PropertyRisks;
    error?: boolean;
  }>({ key: "" });
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    setState({ key });
    const query = new URLSearchParams({
      lng: String(point.lng),
      lat: String(point.lat),
      kind,
      reference,
    });
    fetch(`/api/v1/map/property-risks?${query}`, {
      signal: AbortSignal.any([controller.signal, AbortSignal.timeout(25_000)]),
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("Risks unavailable");
        return parsePropertyRisks(await response.json());
      })
      .then((data) => {
        if (!controller.signal.aborted) setState({ key, data });
      })
      .catch(() => {
        if (!controller.signal.aborted) setState({ key, error: true });
      });
    return () => controller.abort();
    // The reference identifies the request; the point only locates it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, attempt, enabled]);
  const current = state.key === key ? state : { key };
  return {
    data: current.data,
    error: current.error === true,
    loading: enabled && !current.data && !current.error,
    retry,
  };
}
