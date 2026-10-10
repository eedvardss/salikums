"use client";

import { useCallback, useEffect, useState } from "react";

type Owner = [status: string, person: string];
export type PremiseGroup = {
  reference: string;
  name: string;
  use: string;
  floor: number | null;
  premises: number | null;
  areaM2: number | null;
};
export type BuildingDetail = {
  kindName?: string;
  wearGroup?: string;
  wearPercent?: number;
  wearDate?: string;
  elements?: { name: string; materials: string[]; year: number | null }[];
  volumeM3?: number;
  areas?: Partial<Record<AreaKey, number>>;
  premiseGroupCount?: number;
  improvements?: string[];
  unauthorised?: boolean;
  notForLandBook?: boolean;
};
export type TaxEstimate = {
  reason: string;
  merchant?: number;
  natural?: { min: number; max: number } | null;
  owners?: string[];
  law: string;
  rules: string;
};
export type CadastralDetails = {
  kind: "parcel" | "building";
  reference: string;
  municipality: string;
  building: BuildingDetail | null;
  premiseGroups: PremiseGroup[];
  premiseGroupsLimited: boolean;
  ownership: {
    properties: {
      reference: string;
      kind: string;
      division: string;
      owners: Owner[];
    }[];
    flats: {
      kind: string;
      count: number;
      persons: Record<string, number>;
      mixed: number;
      unknown: number;
    }[];
    building: Owner[];
  } | null;
  marks: { scope: string; label: string; date: string }[];
  composition: {
    property: string;
    propertyKind: string;
    divided: string;
    objects: {
      type: "parcel" | "building";
      reference: string;
      use: string;
      value: number | null;
      date: string;
    }[];
    total: number | null;
  } | null;
  tax: TaxEstimate | null;
  sources: { resource: string; preparedAt: string }[];
  unavailable: string[];
};

// MK 18.02.2020. noteikumi Nr. 103 "Kadastrālās vērtēšanas noteikumi", 6. pielikums
// (MK 17.12.2024. noteikumu Nr. 887 redakcijā): būves nolietojuma grupas.
const WEAR: Record<string, string> = {
  V1: "0–12 % · jauna, ļoti labā tehniskā stāvoklī",
  V2: "13–32 % · labā tehniskā stāvoklī",
  V3: "33–52 % · apmierinošā tehniskā stāvoklī",
  V4: "53–84 % · neapmierinošā tehniskā stāvoklī",
  V5: "85–100 % · kritiskā stāvoklī vai sabrukusi",
};
export function wearLabel(building: BuildingDetail) {
  if (building.wearGroup && WEAR[building.wearGroup])
    return `${building.wearGroup} · ${WEAR[building.wearGroup]}`;
  if (building.wearPercent != null) return `${building.wearPercent} %`;
  return "";
}

export type AreaKey =
  | "total"
  | "useful"
  | "flats"
  | "living"
  | "flatAuxiliary"
  | "flatOuter"
  | "nonResidential"
  | "shared";
export const AREA_LABELS: [AreaKey, string][] = [
  ["useful", "Lietderīgā platība"],
  ["flats", "Dzīvokļu platība"],
  ["living", "dzīvojamā"],
  ["flatAuxiliary", "palīgplatība"],
  ["flatOuter", "ārtelpas"],
  ["nonResidential", "Nedzīvojamo telpu platība"],
  ["shared", "Koplietošanas platība"],
];
export const SUB_AREAS = new Set<AreaKey>([
  "living",
  "flatAuxiliary",
  "flatOuter",
]);

const PERSONS: Record<string, [one: string, many: string]> = {
  "fiziska persona": ["fiziska persona", "fiziskas personas"],
  "juridiska persona": ["juridiska persona", "juridiskas personas"],
  valsts: ["valsts", "valsts"],
  pašvaldība: ["pašvaldība", "pašvaldība"],
  cits: ["cits", "citi"],
};
export function personLabel(person: string, count = 1) {
  const label = PERSONS[person];
  return label ? label[count === 1 ? 0 : 1] : "";
}
export function ownerLabel(owners: Owner[]) {
  const byStatus = new Map<string, string[]>();
  for (const [status, person] of owners) {
    const label = personLabel(person);
    if (label) byStatus.set(status, [...(byStatus.get(status) ?? []), label]);
  }
  return [...byStatus]
    .map(([status, people]) => `${status}: ${people.join(", ")}`)
    .join(" · ");
}
/**
 * The owner types of the selected object in one line for the header, e.g.
 * "Īpašnieks: fiziska persona" or "Dzīvokļu īpašnieki: fiziskas personas 8".
 * The source gives person types only, never names.
 */
export function ownerSummary(details: CadastralDetails | undefined) {
  const o = details?.ownership;
  if (!o) return "";
  const lines = [
    details.kind === "building" && o.building.length
      ? ownerLabel(o.building)
      : "",
    ...(details.kind === "building" && o.building.length
      ? []
      : o.properties.map((p) => ownerLabel(p.owners))),
    ...o.flats.map((group) => {
      const people = Object.entries(group.persons)
        .map(([person, count]) => `${personLabel(person, count)} ${count}`)
        .join(", ");
      return people ? `Dzīvokļu īpašnieki: ${people}` : "";
    }),
  ].filter(Boolean);
  return [...new Set(lines)].join(" · ");
}
export function premisesLabel(count: number) {
  return `${count} ${count % 10 === 1 && count % 100 !== 11 ? "telpa" : "telpas"}`;
}
export function floorLabel(floor: number | null) {
  if (floor == null) return "";
  return floor < 0 ? `${floor}. stāvs (pazemes)` : `${floor}. stāvs`;
}

export const TAX_REASONS: Record<string, string> = {
  divided:
    "Dzīvokļu mājā nodokli aprēķina katram dzīvokļa īpašumam atsevišķi — kopējais aprēķins netiek rādīts.",
  "no-property":
    "Objekts nav atrasts kā viena nekustamā īpašuma sastāvs — aprēķins netiek rādīts.",
  "missing-value":
    "Nav visu sastāva objektu fiskālo vērtību — aprēķins netiek rādīts.",
  "flats-in-non-residential":
    "Ēkā ar citu lietošanas veidu ir dzīvokļi; to daļu ar mājokļa likmēm no atvērtajiem datiem nevar noteikt.",
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw new Error("Invalid cadastral details");
  return value as Record<string, unknown>;
}
function list(value: unknown, max: number) {
  return Array.isArray(value) ? value.slice(0, max) : [];
}
function text(value: unknown, max = 300) {
  return typeof value === "string" ? value.slice(0, max) : "";
}
function numeric(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}
function owners(value: unknown): Owner[] {
  return list(value, 20)
    .filter(
      (v): v is Owner =>
        Array.isArray(v) &&
        v.length === 2 &&
        typeof v[0] === "string" &&
        typeof v[1] === "string",
    )
    .map(([status, person]) => [status.slice(0, 60), person.slice(0, 40)]);
}

export function parseCadastralDetails(
  value: unknown,
  kind: CadastralDetails["kind"],
  reference: string,
): CadastralDetails {
  const body = object(value);
  if (body.kind !== kind || body.reference !== reference)
    throw new Error("Invalid cadastral identity");
  let building: BuildingDetail | null = null;
  if (body.building) {
    const raw = object(body.building);
    building = {};
    for (const key of ["kindName", "wearGroup", "wearDate"] as const)
      if (text(raw[key])) building[key] = text(raw[key]);
    for (const key of ["wearPercent", "volumeM3", "premiseGroupCount"] as const)
      if (numeric(raw[key]) != null) building[key] = numeric(raw[key])!;
    for (const key of ["unauthorised", "notForLandBook"] as const)
      if (raw[key] === true) building[key] = true;
    building.elements = list(raw.elements, 20).map((v) => {
      const row = object(v);
      return {
        name: text(row.name),
        materials: list(row.materials, 6).map((m) => text(m)),
        year: numeric(row.year),
      };
    });
    if (raw.areas) {
      const areas = object(raw.areas);
      building.areas = {};
      for (const [key] of [["total"], ...AREA_LABELS] as [AreaKey][])
        if (numeric(areas[key]) != null)
          building.areas[key] = numeric(areas[key])!;
    }
    building.improvements = list(raw.improvements, 30).map((v) => text(v));
  }
  const ownership = body.ownership ? object(body.ownership) : null;
  const composition = body.composition ? object(body.composition) : null;
  const tax = body.tax ? object(body.tax) : null;
  const natural = tax?.natural ? object(tax.natural) : null;
  return {
    kind,
    reference,
    municipality: text(body.municipality, 80),
    building,
    premiseGroups: list(body.premiseGroups, 1000).map((v) => {
      const row = object(v);
      return {
        reference: text(row.reference, 17),
        name: text(row.name, 120),
        use: text(row.use, 200),
        floor: numeric(row.floor),
        premises: numeric(row.premises),
        areaM2: numeric(row.areaM2),
      };
    }),
    premiseGroupsLimited: body.premiseGroupsLimited === true,
    ownership: ownership && {
      properties: list(ownership.properties, 10).map((v) => {
        const row = object(v);
        return {
          reference: text(row.reference, 11),
          kind: text(row.kind, 80),
          division: text(row.division, 80),
          owners: owners(row.owners),
        };
      }),
      flats: list(ownership.flats, 5).map((v) => {
        const row = object(v);
        const persons: Record<string, number> = {};
        for (const [person, count] of Object.entries(object(row.persons)))
          if (PERSONS[person] && numeric(count))
            persons[person] = count as number;
        return {
          kind: text(row.kind, 80),
          count: numeric(row.count) ?? 0,
          persons,
          mixed: numeric(row.mixed) ?? 0,
          unknown: numeric(row.unknown) ?? 0,
        };
      }),
      building: owners(ownership.building),
    },
    marks: list(body.marks, 50).map((v) => {
      const row = object(v);
      return {
        scope: text(row.scope, 20),
        label: text(row.label),
        date: text(row.date, 10),
      };
    }),
    composition: composition && {
      property: text(composition.property, 11),
      propertyKind: text(composition.propertyKind, 80),
      divided: text(composition.divided, 80),
      objects: list(composition.objects, 50).map((v) => {
        const row = object(v);
        return {
          type: row.type === "building" ? "building" : "parcel",
          reference: text(row.reference, 14),
          use: text(row.use, 200),
          value: numeric(row.value),
          date: text(row.date, 10),
        };
      }),
      total: numeric(composition.total),
    },
    tax: tax && {
      reason: text(tax.reason, 40),
      merchant: numeric(tax.merchant) ?? undefined,
      natural:
        natural && numeric(natural.min) != null && numeric(natural.max) != null
          ? { min: natural.min as number, max: natural.max as number }
          : null,
      owners: list(tax.owners, 5).map((v) => text(v, 40)),
      law: "https://likumi.lv/ta/id/43913-par-nekustama-ipasuma-nodokli",
      rules:
        text(tax.rules) === "https://www.riga.lv/lv/nekustama-ipasuma-nodoklis"
          ? text(tax.rules)
          : "",
    },
    sources: list(body.sources, 10).map((v) => {
      const row = object(v);
      return {
        resource: text(row.resource, 20),
        preparedAt: text(row.preparedAt, 10),
      };
    }),
    unavailable: list(body.unavailable, 10).map((v) => text(v, 20)),
  };
}

type State = { key: string; data?: CadastralDetails; error?: string };
export function useCadastralDetails(
  kind: CadastralDetails["kind"],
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
    fetch(`/api/v1/map/cadastre/details/${kind}/${reference}`, {
      signal: controller.signal,
      cache: "no-store",
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("Cadastral details unavailable");
        return parseCadastralDetails(await response.json(), kind, reference);
      })
      .then((data) => {
        if (active) setState({ key, data });
      })
      .catch(() => {
        if (active)
          setState({ key, error: "Ēkas un īpašuma dati šobrīd nav pieejami." });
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
