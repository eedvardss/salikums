"use client";
import { useEffect, useMemo, useState } from "react";
import { useCadastralDetails } from "../lib/map-cadastral-details";
import { useCadastralProfile } from "../lib/map-cadastral-profile";
import {
  fetchPropertyContext,
  fetchPropertyFacts,
  type PropertyContext,
  type PropertyFeature,
} from "../lib/map-property-context";
import { buildFindings, CADASTRE_SOURCE } from "../lib/map-property-findings";
import { usePlaceChecks, usePropertyRisks } from "../lib/use-property-checks";

type Point = { lng: number; lat: number };

const CONTEXT_TIMEOUT_MS = 10_000;
const FACTS_TIMEOUT_MS = 12_000;

/** The parcel and buildings at a point, and which of them is selected. */
export function usePropertyAtPoint(
  point: Point,
  preferParcel: boolean,
  onSelectionChange: (feature: PropertyFeature | null) => void,
) {
  const key = `${point.lng.toFixed(7)},${point.lat.toFixed(7)}`;
  const [state, setState] = useState<{
    key: string;
    data?: PropertyContext;
    error?: string;
  }>({ key });
  const [reference, setReference] = useState("");
  useEffect(() => {
    const abort = new AbortController();
    setState({ key });
    setReference("");
    onSelectionChange(null);
    fetchPropertyContext(
      point,
      AbortSignal.any([abort.signal, AbortSignal.timeout(CONTEXT_TIMEOUT_MS)]),
    )
      .then((data) => {
        if (abort.signal.aborted) return;
        const parcel = data.parcel?.properties.reference;
        setState({ key, data });
        setReference(
          (preferParcel ? parcel : data.hit?.reference) ??
            parcel ??
            data.buildings[0]?.properties.reference ??
            "",
        );
      })
      .catch(() => {
        if (!abort.signal.aborted)
          setState({
            key,
            error: "Kadastra objektus pašlaik neizdevās ielādēt.",
          });
      });
    return () => {
      abort.abort();
      onSelectionChange(null);
    };
    // Only coordinates, not the parent-created object, identify this request.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, preferParcel, onSelectionChange]);

  // A result for another point is never shown under this one.
  const current = state.key === key ? state : undefined;
  const data = current?.data;
  const feature =
    data?.parcel?.properties.reference === reference
      ? data.parcel
      : (data?.buildings.find(
          (building) => building.properties.reference === reference,
        ) ?? null);
  return { data, error: current?.error, reference, setReference, feature };
}

/** What the cadastre and the risk and planning registers say about one object. */
export function usePropertyRegisters(
  feature: PropertyFeature | null,
  point: Point,
) {
  const isBuilding = feature?.properties.kind === "buildings";
  const kind = isBuilding ? "building" : "parcel";
  const reference = feature?.properties.reference ?? "";
  const validReference = (isBuilding ? /^\d{14}$/ : /^\d{11}$/).test(reference);
  const checkPoint = feature?.properties.point ?? point;
  const profile = useCadastralProfile(kind, reference);
  const details = useCadastralDetails(kind, reference);
  const risks = usePropertyRisks(checkPoint, kind, reference, validReference);
  const place = usePlaceChecks(checkPoint);

  const preparedAt = profile.data?.sources.find(
    (source) => source.preparedAt,
  )?.preparedAt;
  const encumbranceSource = useMemo(
    () => ({ ...CADASTRE_SOURCE, date: preparedAt ?? null }),
    [preparedAt],
  );
  const findings = useMemo(
    () =>
      buildFindings({
        encumbrances: profile.data?.encumbrances ?? null,
        encumbranceSource,
        risks: risks.data ?? null,
        checks: place.checks,
        marks: details.data?.marks,
        flags: {
          unauthorised: details.data?.building?.unauthorised,
          notForLandBook: details.data?.building?.notForLandBook,
        },
      }),
    [
      profile.data?.encumbrances,
      encumbranceSource,
      risks.data,
      place.checks,
      details.data?.marks,
      details.data?.building?.unauthorised,
      details.data?.building?.notForLandBook,
    ],
  );
  return {
    kind,
    isBuilding,
    validReference,
    profile,
    details,
    risks,
    place,
    findings,
  } as const;
}

/** The live map service's extra facts about a building, and whether that service failed. */
export function usePropertyMapFacts(feature: PropertyFeature | null) {
  const [loaded, setLoaded] = useState<{
    reference: string;
    facts: Record<string, unknown> | null;
    failed: boolean;
  } | null>(null);
  useEffect(() => {
    setLoaded(null);
    // Everything shown about a parcel comes from the stored cadastre.
    if (feature?.properties.kind !== "buildings") return;
    const abort = new AbortController();
    const { reference } = feature.properties;
    fetchPropertyFacts(
      feature,
      AbortSignal.any([abort.signal, AbortSignal.timeout(FACTS_TIMEOUT_MS)]),
    )
      .then((facts) => {
        if (!abort.signal.aborted)
          setLoaded({ reference, facts, failed: false });
      })
      .catch(() => {
        if (!abort.signal.aborted)
          setLoaded({ reference, facts: null, failed: true });
      });
    return () => abort.abort();
  }, [feature]);
  const current =
    feature && loaded?.reference === feature.properties.reference
      ? loaded
      : null;
  return { facts: current?.facts ?? null, failed: current?.failed ?? false };
}
