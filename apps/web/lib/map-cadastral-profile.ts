"use client";

import { useCallback, useEffect, useState } from "react";

export type CadastralFacts = {
  areaM2?: number;
  footprintM2?: number;
  floors?: number;
  undergroundFloors?: number;
  name?: string;
  useCode?: string;
  use?: string;
  useStartYear?: string;
  acceptedYears?: string;
  surveyDate?: string;
  preregistered?: boolean;
  notExisting?: boolean;
  parcelReferences?: string[];
  purposes?: { code: string; name: string; areaM2: number | null }[];
};
export type CadastralProfile = {
  kind: "parcel" | "building";
  reference: string;
  facts: CadastralFacts;
  values: {
    kind: "fisc" | "univ";
    amount: number;
    date: string;
    description: string;
  }[];
  encumbrances: {
    code: string;
    name: string;
    date: string;
    area: number | null;
    unit: string;
    number: string;
  }[];
  encumbranceCount: number;
  sources: {
    name: string;
    url: string;
    preparedAt: string;
    fetchedAt: string;
  }[];
  unavailable: string[];
};
function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw new Error("Invalid cadastral response");
  return value as Record<string, unknown>;
}
function numeric(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value) && value >= 0;
}
function text(value: unknown, max = 600) {
  return typeof value === "string" ? value.slice(0, max) : "";
}
export function parseCadastralProfile(
  value: unknown,
  kind: CadastralProfile["kind"],
  reference: string,
): CadastralProfile {
  const body = object(value);
  if (
    body.kind !== kind ||
    body.reference !== reference ||
    !Array.isArray(body.values) ||
    body.values.length > 12 ||
    !Array.isArray(body.sources) ||
    body.sources.length > 3
  )
    throw new Error("Invalid cadastral identity");
  const raw = object(body.facts);
  const facts: CadastralFacts = {};
  for (const key of [
    "areaM2",
    "footprintM2",
    "floors",
    "undergroundFloors",
  ] as const)
    if (numeric(raw[key])) facts[key] = raw[key];
  for (const key of [
    "name",
    "useCode",
    "use",
    "useStartYear",
    "acceptedYears",
    "surveyDate",
  ] as const)
    if (text(raw[key])) facts[key] = text(raw[key]);
  for (const key of ["preregistered", "notExisting"] as const)
    if (raw[key] === true) facts[key] = true;
  if (Array.isArray(raw.parcelReferences))
    facts.parcelReferences = raw.parcelReferences
      .filter((v): v is string => typeof v === "string" && /^\d{11}$/.test(v))
      .slice(0, 50);
  if (Array.isArray(raw.purposes))
    facts.purposes = raw.purposes
      .slice(0, 30)
      .map((v) => {
        const row = object(v);
        return {
          code: text(row.code, 20),
          name: text(row.name),
          areaM2: numeric(row.areaM2) ? row.areaM2 : null,
        };
      })
      .filter((v) => v.code && v.name);
  const values: CadastralProfile["values"] = body.values.map((v) => {
    const row = object(v);
    if (
      (row.kind !== "fisc" && row.kind !== "univ") ||
      !numeric(row.amount) ||
      !/^\d{4}-\d{2}-\d{2}$/.test(String(row.date))
    )
      throw new Error("Invalid cadastral value");
    return {
      kind: row.kind,
      amount: row.amount,
      date: text(row.date, 10),
      description: text(row.description),
    };
  });
  return {
    kind,
    reference,
    facts,
    values,
    encumbrances: Array.isArray(body.encumbrances)
      ? body.encumbrances
          .slice(0, 100)
          .map((v) => {
            const row = object(v);
            return {
              code: text(row.code, 30),
              name: text(row.name),
              date: text(row.date, 10),
              area: numeric(row.area) ? row.area : null,
              unit: text(row.unit, 30),
              number: text(row.number, 30),
            };
          })
          .filter((v) => v.code && v.name)
      : [],
    encumbranceCount: numeric(body.encumbranceCount)
      ? body.encumbranceCount
      : 0,
    sources: body.sources.map((v) => {
      const row = object(v);
      return {
        name: text(row.name),
        url: "https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atvertie-dati",
        preparedAt: text(row.preparedAt, 10),
        fetchedAt: text(row.fetchedAt, 50),
      };
    }),
    unavailable: Array.isArray(body.unavailable)
      ? body.unavailable
          .filter((v): v is string => typeof v === "string")
          .slice(0, 3)
      : [],
  };
}

type State = { key: string; data?: CadastralProfile; error?: string };
export function useCadastralProfile(
  kind: CadastralProfile["kind"],
  reference: string,
) {
  const key = `${kind}:${reference}`;
  const valid = (kind === "parcel" ? /^\d{11}$/ : /^\d{14}$/).test(reference);
  const [state, setState] = useState<State>({ key: "" });
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  useEffect(() => {
    if (!valid) return;
    const controller = new AbortController();
    let active = true;
    const timeout = window.setTimeout(() => controller.abort(), 150_000);
    setState({ key });
    fetch(`/api/v1/map/cadastre/profile/${kind}/${reference}`, {
      signal: controller.signal,
      cache: "no-store",
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("Cadastral facts unavailable");
        return parseCadastralProfile(await response.json(), kind, reference);
      })
      .then((data) => {
        if (active) setState({ key, data });
      })
      .catch(() => {
        if (active)
          setState({ key, error: "Kadastra papilddati šobrīd nav pieejami." });
      })
      .finally(() => window.clearTimeout(timeout));
    return () => {
      active = false;
      controller.abort();
      window.clearTimeout(timeout);
    };
  }, [kind, reference, key, valid, attempt]);
  const current = state.key === key ? state : { key };
  return {
    data: current.data,
    error: current.error,
    loading: valid && !current.data && !current.error,
    retry,
  };
}
