export type MarketKind = "land" | "house" | "apartment";
export type MarketContext = {
  kind: MarketKind;
  useCode: string;
  radiusM: number;
  period: { from: string; to: string };
  count: number;
  limited: boolean;
  statistics: null | {
    medianPriceM2: number;
    middleHalfLowM2: number;
    middleHalfHighM2: number;
    medianAmount: number;
  };
  items: {
    id: string;
    reference: string;
    address: string;
    date: string;
    amount: number;
    areaM2: number;
    priceM2: number;
    distanceM: number;
    /** The sale's property point, when the source gives one. */
    point: { lng: number; lat: number } | null;
  }[];
  source: { url: string; modifiedAt: string | null };
  excluded: {
    ownershipOrBundle: number;
    duplicateRows: number;
    invalid: number;
  };
};
const sourceUrls: Record<MarketKind, string> = {
  land: "https://data.gov.lv/dati/dataset/darijumi-ar-zemes-vienibam",
  house: "https://data.gov.lv/dati/dataset/darijumi-ar-zemes-vienibam-un-buvem",
  apartment: "https://data.gov.lv/dati/dataset/darijumi-ar-telpu-grupam",
};
function obj(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw new Error("Invalid market response");
  return value as Record<string, unknown>;
}
function num(value: unknown) {
  if (typeof value !== "number" || !Number.isFinite(value) || value < 0)
    throw new Error("Invalid market value");
  return value;
}
function text(value: unknown, length = 300) {
  if (typeof value !== "string") throw new Error("Invalid market text");
  return value.slice(0, length);
}
export function parseMarketContext(
  value: unknown,
  kind: MarketKind,
  useCode: string,
): MarketContext {
  const body = obj(value);
  if (
    body.kind !== kind ||
    body.useCode !== useCode ||
    !Array.isArray(body.items) ||
    body.items.length > 12
  )
    throw new Error("Invalid market identity");
  const period = obj(body.period),
    source = obj(body.source),
    excluded = obj(body.excluded);
  let statistics: MarketContext["statistics"] = null;
  if (body.statistics != null) {
    const stats = obj(body.statistics);
    statistics = {
      medianPriceM2: num(stats.medianPriceM2),
      middleHalfLowM2: num(stats.middleHalfLowM2),
      middleHalfHighM2: num(stats.middleHalfHighM2),
      medianAmount: num(stats.medianAmount),
    };
    if (
      body.limited === true ||
      num(body.count) < 5 ||
      statistics.middleHalfLowM2 > statistics.middleHalfHighM2
    )
      throw new Error("Unreliable market statistics");
  }
  return {
    kind,
    useCode,
    radiusM: num(body.radiusM),
    period: { from: text(period.from, 10), to: text(period.to, 10) },
    count: num(body.count),
    limited: body.limited === true,
    statistics,
    items: body.items.map((item) => {
      const row = obj(item);
      return {
        id: text(row.id, 30),
        reference: text(row.reference, 17),
        address: text(row.address),
        date: text(row.date, 10),
        amount: num(row.amount),
        areaM2: num(row.areaM2),
        priceM2: num(row.priceM2),
        distanceM: num(row.distanceM),
        point:
          Number.isFinite(row.lng) && Number.isFinite(row.lat)
            ? { lng: row.lng as number, lat: row.lat as number }
            : null,
      };
    }),
    source: {
      url: sourceUrls[kind],
      modifiedAt:
        typeof source.modifiedAt === "string" ? source.modifiedAt : null,
    },
    excluded: {
      ownershipOrBundle: num(excluded.ownershipOrBundle),
      duplicateRows: num(excluded.duplicateRows),
      invalid: num(excluded.invalid),
    },
  };
}
