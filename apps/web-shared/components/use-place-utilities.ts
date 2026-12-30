import { useEffect, useState } from "react";
import type { HeatingArrears } from "../lib/map-heating-arrears";
import type { HistoricalWaterArrears } from "../lib/map-water-arrears";

export type Tariff = {
  stale?: boolean;
  id: string;
  provider: string;
  territory: string;
  tariff: number;
  vat: "excluded" | "unspecified";
  sourceUpdatedAt: string;
  sourceUrl: string;
  decisionUrl?: string | null;
};
export type Debt = {
  provider: string;
  amount: number;
  asOf: string;
  address: string;
  sourceUrl: string;
  kind: "reported-debt" | "repayment-agreement";
  repaymentDelayed?: boolean;
};
type UtilityData = {
  tariffs: Tariff[];
  debts: Debt[];
  /** Whether the building is in the heating list; null outside Rīga. */
  heatingArrears?: HeatingArrears | null;
  /** A dated historical report, kept apart from the live debts above. */
  historicalWaterArrears?: HistoricalWaterArrears | null;
};
/** Heat tariffs and building debts published for the address; null until they are loaded. */
export function usePlaceUtilities(address: string | null | undefined) {
  const [loaded, setLoaded] = useState<{
    address: string;
    data: UtilityData;
  } | null>(null);
  useEffect(() => {
    if (!address || address.length < 3) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), 30_000);
    fetch(`/api/v1/map/utilities?${new URLSearchParams({ address })}`, {
      signal: controller.signal,
      cache: "no-store",
    })
      .then(async (response) => {
        if (!response.ok) return;
        const data = (await response.json()) as UtilityData;
        if (
          !controller.signal.aborted &&
          Array.isArray(data.tariffs) &&
          Array.isArray(data.debts)
        ) {
          setLoaded({ address, data });
        }
      })
      .catch(() => {})
      .finally(() => window.clearTimeout(timer));
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [address]);
  return loaded && loaded.address === address ? loaded.data : null;
}
