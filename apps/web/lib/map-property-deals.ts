export type DealTarget = "building" | "parcel";
export type DealParty = {
  count: number | null;
  type: string | null;
  kinds: { label: string; count: number }[];
};
export type DealObject = {
  reference?: string;
  label: string;
  type?: string;
  areaM2?: number;
  rooms?: number;
  floor?: string;
  floors?: number;
  share?: string;
  land?: { share?: string | null; areaM2?: number | null };
};
export type PropertyDeal = {
  id: string;
  date: string;
  amount: number | null;
  address: string | null;
  kind: "apartment" | "house" | "land";
  propertyType: string | null;
  objectCount: number;
  composition: string | null;
  priceM2: number | null;
  objects: DealObject[];
  seller: DealParty | null;
  buyer: DealParty | null;
};
export type DealMedian = { count: number; medianPriceM2: number | null };
export type PropertyDeals = {
  kind: DealTarget;
  reference: string;
  unit: string | null;
  count: number;
  limited: boolean;
  deals: PropertyDeal[];
  units: { reference: string; label: string; count: number }[];
  summary: {
    basis: "flats" | "all";
    recent: DealMedian & { from: string };
    all: DealMedian;
  };
  source: {
    importedAt: string | null;
    datasets: {
      name: string;
      url: string;
      modifiedAt: string | null;
      from: string | null;
      to: string | null;
    }[];
  };
};

function obj(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw new Error("Invalid deal response");
  return value as Record<string, unknown>;
}
const optionalNumber = (value: unknown) =>
  typeof value === "number" && Number.isFinite(value) && value >= 0
    ? value
    : null;
const optionalText = (value: unknown, length = 300) =>
  typeof value === "string" && value.trim() ? value.slice(0, length) : null;
function list(value: unknown, max: number) {
  if (!Array.isArray(value) || value.length > max)
    throw new Error("Invalid deal list");
  return value;
}
function party(value: unknown): DealParty | null {
  if (value == null) return null;
  const body = obj(value);
  return {
    count: optionalNumber(body.count),
    type: optionalText(body.type, 80),
    kinds: list(body.kinds, 20).map((item) => {
      const kind = obj(item);
      return {
        label: optionalText(kind.label, 80) ?? "",
        count: optionalNumber(kind.count) ?? 1,
      };
    }),
  };
}
function dealObject(value: unknown): DealObject {
  const body = obj(value);
  const land = body.land == null ? undefined : obj(body.land);
  const item: DealObject = { label: optionalText(body.label, 40) ?? "Objekts" };
  const reference = optionalText(body.reference, 17);
  if (reference && /^\d{11,17}$/.test(reference)) item.reference = reference;
  for (const key of ["type", "floor", "share"] as const) {
    const text = optionalText(body[key], 120);
    if (text) item[key] = text;
  }
  for (const key of ["areaM2", "rooms", "floors"] as const) {
    const number = optionalNumber(body[key]);
    if (number != null) item[key] = number;
  }
  if (land)
    item.land = {
      share: optionalText(land.share, 30),
      areaM2: optionalNumber(land.areaM2),
    };
  return item;
}
function median(value: unknown): DealMedian {
  const body = obj(value);
  return {
    count: optionalNumber(body.count) ?? 0,
    medianPriceM2: optionalNumber(body.medianPriceM2),
  };
}
const safeUrl = (value: unknown) =>
  typeof value === "string" &&
  value.startsWith("https://data.gov.lv/dati/dataset/")
    ? value
    : "https://data.gov.lv/dati/dataset/darijumi-ar-telpu-grupam";

export function parsePropertyDeals(
  value: unknown,
  kind: DealTarget,
  reference: string,
): PropertyDeals {
  const body = obj(value);
  if (body.kind !== kind || body.reference !== reference)
    throw new Error("Invalid deal identity");
  const summary = obj(body.summary);
  const recent = obj(summary.recent);
  const source = obj(body.source);
  return {
    kind,
    reference,
    unit: optionalText(body.unit, 17),
    count: optionalNumber(body.count) ?? 0,
    limited: body.limited === true,
    deals: list(body.deals, 200).map((item) => {
      const deal = obj(item);
      const dealKind = deal.kind;
      if (
        dealKind !== "apartment" &&
        dealKind !== "house" &&
        dealKind !== "land"
      )
        throw new Error("Invalid deal kind");
      return {
        id: optionalText(deal.id, 20) ?? "",
        date: optionalText(deal.date, 10) ?? "",
        amount: optionalNumber(deal.amount),
        address: optionalText(deal.address),
        kind: dealKind,
        propertyType: optionalText(deal.propertyType, 80),
        objectCount: optionalNumber(deal.objectCount) ?? 1,
        composition: optionalText(deal.composition, 80),
        priceM2: optionalNumber(deal.priceM2),
        objects: list(deal.objects, 500).map(dealObject),
        seller: party(deal.seller),
        buyer: party(deal.buyer),
      };
    }),
    units: list(body.units, 5000).map((item) => {
      const unit = obj(item);
      return {
        reference: optionalText(unit.reference, 17) ?? "",
        label: optionalText(unit.label, 40) ?? "",
        count: optionalNumber(unit.count) ?? 0,
      };
    }),
    summary: {
      basis: summary.basis === "flats" ? "flats" : "all",
      recent: { ...median(recent), from: optionalText(recent.from, 10) ?? "" },
      all: median(summary.all),
    },
    source: {
      importedAt: optionalText(source.importedAt, 40),
      datasets: list(source.datasets, 3).map((item) => {
        const dataset = obj(item);
        return {
          name: optionalText(dataset.name, 80) ?? "VZD darījumu dati",
          url: safeUrl(dataset.url),
          modifiedAt: optionalText(dataset.modifiedAt, 40),
          from: optionalText(dataset.from, 10),
          to: optionalText(dataset.to, 10),
        };
      }),
    },
  };
}

const area = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 });
const whole = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 0 });

/** "Fiziskā persona · 2 × LR pilsonis" — publisher categories only. */
export function partyLabel(value: DealParty | null) {
  if (!value) return "nav norādīts";
  const kinds = value.kinds
    .filter((kind) => kind.label && kind.label !== value.type)
    .map((kind) =>
      kind.count > 1 ? `${kind.count} × ${kind.label}` : kind.label,
    );
  return [value.type, ...kinds].filter(Boolean).join(" · ") || "nav norādīts";
}

/** The facts a row leads with: area, rooms, floor. */
export function objectCore(item: DealObject) {
  const facts: string[] = [];
  if (item.areaM2) facts.push(`${area.format(item.areaM2)} m²`);
  if (item.rooms) facts.push(`${item.rooms} ist.`);
  if (item.floor) facts.push(`${item.floor}. stāvs`);
  return facts.join(" · ");
}

/** The secondary facts kept for the expanded row: building floors, ownership and land share. */
export function objectExtra(item: DealObject) {
  const facts: string[] = [];
  if (item.floors) facts.push(`${item.floors} st. ēka`);
  if (item.share) facts.push(`daļa ${item.share}`);
  if (item.land?.share || item.land?.areaM2)
    facts.push(
      `zeme ${[
        item.land.share,
        item.land.areaM2 ? `${area.format(item.land.areaM2)} m²` : null,
      ]
        .filter(Boolean)
        .join(", ")}`,
    );
  return facts.join(" · ");
}

export const priceM2Text = (value: number | null) =>
  value ? `${whole.format(value)} €/m²` : "";
