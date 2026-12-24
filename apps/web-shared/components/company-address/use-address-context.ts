import { useCallback, useEffect, useRef, useState } from "react";
import type { MapPoint } from "@design/company-location-map";

type Neighbour = {
  registration_number: string;
  name: string;
  status: string;
  address: string;
};
export type AddressContext = {
  status: "resolved" | "unresolved" | "unavailable";
  company: { address: string; address_code: string | null };
  address: { label: string; updated_at: string | null } | null;
  map_point: MapPoint | null;
  registered_companies: {
    items: Neighbour[];
    total: number;
    /** Of `total`, the ones still active in the register. */
    active?: number;
    limit: number;
    offset: number;
  };
  source: {
    publisher: string;
    url: string;
    licence: string;
    licence_url: string;
    observed_at: string | null;
    storage?: "local_snapshot";
    source_modified_at?: string;
  };
  notes: string[];
};

/** The highest list offset the API accepts. */
const MAX_NEIGHBOURS = 100000;

/** The address of a company and its neighbours there, which grow page by page. */
export function useAddressContext(company: string) {
  const [data, setData] = useState<AddressContext | null>(null);
  const [offset, setOffset] = useState(0);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const nextOffset = useRef(0);
  useEffect(() => {
    const abort = new AbortController();
    setBusy(true);
    setError("");
    fetch(`/api/v1/companies/${company}/address?offset=${offset}`, {
      signal: abort.signal,
    })
      .then(async (response) => {
        if (!response.ok)
          throw new Error("Adreses kontekstu neizdevās ielādēt.");
        return response.json() as Promise<AddressContext>;
      })
      .then((result) => {
        if (abort.signal.aborted) return;
        const page = result.registered_companies;
        if (page.items.length === 0 && page.total > offset) throw new Error();
        nextOffset.current = offset + page.items.length;
        setData((previous) => ({
          ...result,
          registered_companies: {
            ...result.registered_companies,
            items:
              offset && previous
                ? [
                    ...new Map(
                      [
                        ...previous.registered_companies.items,
                        ...result.registered_companies.items,
                      ].map((item) => [item.registration_number, item]),
                    ).values(),
                  ]
                : result.registered_companies.items,
          },
        }));
      })
      .catch(() => {
        if (!abort.signal.aborted)
          setError("Adreses kontekstu neizdevās ielādēt.");
      })
      .finally(() => {
        if (!abort.signal.aborted) setBusy(false);
      });
    return () => abort.abort();
  }, [company, offset, attempt]);

  const loadMore = useCallback(() => {
    setBusy(true);
    if (error) setAttempt((n) => n + 1);
    else setOffset(nextOffset.current);
  }, [error]);

  const neighbours = data?.registered_companies;
  return {
    data,
    busy,
    error,
    retry: () => setAttempt((n) => n + 1),
    loadMore,
    /** Neighbours still to load. */
    left: neighbours
      ? Math.min(neighbours.total, MAX_NEIGHBOURS) - neighbours.items.length
      : 0,
    /** More neighbours exist than the pages reached. */
    incomplete: !!neighbours && nextOffset.current < neighbours.total,
  };
}
