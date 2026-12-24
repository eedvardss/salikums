"use client";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type RefObject,
} from "react";
import * as maplibregl from "maplibre-gl";
import type { MapSelection } from "@shared/lib/map-url-state";

type MapPoint = { longitude: number; latitude: number; precision?: string };
type RegisteredCompany = {
  registration_number: string;
  name: string;
  status: string;
};
export type AddressDetail = {
  status: string;
  address: { code: string; label: string; updated_at?: string } | null;
  map_point: MapPoint | null;
  company?: { name?: string; address: string; address_code: string };
  registered_companies: {
    items: RegisteredCompany[];
    total: number;
    has_more?: boolean;
    next_offset?: number | null;
    limited?: boolean;
  };
  source?: { url: string; publisher: string; licence: string };
  notes?: string[];
};

const SELECTED_ZOOM = 17;

/**
 * The searched address or company: its details (with paged companies at the
 * address) and a pin the camera flies to unless the URL restored a view.
 */
export function useMapSelection(
  map: maplibregl.Map | null,
  root: RefObject<HTMLElement | null>,
  initial: MapSelection | null,
  keepRestoredCamera: boolean,
) {
  const [selection, setSelection] = useState(initial);
  const [detail, setDetail] = useState<AddressDetail | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [offset, setOffset] = useState(0);
  const [attempt, setAttempt] = useState(0);
  const keepCamera = useRef(keepRestoredCamera);

  const select = useCallback((next: MapSelection | null) => {
    keepCamera.current = false;
    setSelection(next);
    setDetail(null);
    setOffset(0);
  }, []);
  const retry = () => setAttempt((value) => value + 1);
  const loadMore = () => {
    if (loading || !detail) return;
    setLoading(true);
    if (error) retry();
    else
      setOffset(
        detail.registered_companies.next_offset ??
          detail.registered_companies.items.length,
      );
  };

  useEffect(() => {
    if (!selection) return;
    const abort = new AbortController();
    setLoading(true);
    setError("");
    const url =
      selection.kind === "company"
        ? `/api/v1/companies/${selection.id}/address?offset=${offset}`
        : `/api/v1/map/address/${selection.id}?offset=${offset}`;
    fetch(url, { signal: abort.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error();
        return response.json() as Promise<AddressDetail>;
      })
      .then((data) => {
        if (abort.signal.aborted) return;
        if (
          offset &&
          !data.registered_companies.items.length &&
          offset < data.registered_companies.total
        )
          throw new Error("Empty page");
        setDetail((old) =>
          offset && old
            ? {
                ...data,
                registered_companies: {
                  ...data.registered_companies,
                  items: [
                    ...old.registered_companies.items,
                    ...data.registered_companies.items,
                  ],
                },
              }
            : data,
        );
      })
      .catch(() => {
        if (!abort.signal.aborted) setError("Adreses datus neizdevās ielādēt.");
      })
      .finally(() => {
        if (!abort.signal.aborted) setLoading(false);
      });
    return () => abort.abort();
  }, [selection, offset, attempt]);

  const longitude = detail?.map_point?.longitude;
  const latitude = detail?.map_point?.latitude;
  useEffect(() => {
    if (!map || longitude === undefined || latitude === undefined) return;
    const marker = new maplibregl.Marker({ color: "#186952" })
      .setLngLat([longitude, latitude])
      .addTo(map);
    if (!offset && !keepCamera.current) {
      const canvas = map.getContainer().getBoundingClientRect();
      const page = root.current;
      const command = page?.querySelector<HTMLElement>(".map-command-panel");
      const panelOverMap =
        command && command.getBoundingClientRect().right > canvas.left + 8;
      // CSS min()/percentage max-height stays unresolved in getComputedStyle.
      // Match the compact sidebar cap so selected pins remain below its surface.
      const compactPanelHeight = Math.min(
        window.innerHeight * 0.7,
        (page?.clientHeight ?? canvas.height) - 60,
      );
      map.easeTo({
        center: [longitude, latitude],
        zoom: SELECTED_ZOOM,
        duration: window.matchMedia("(prefers-reduced-motion: reduce)").matches
          ? 0
          : 700,
        offset: panelOverMap
          ? [
              0,
              Math.max(
                0,
                Math.min(compactPanelHeight / 2, canvas.height / 2 - 70),
              ),
            ]
          : [0, 0],
      });
    }
    return () => {
      marker.remove();
    };
    // The camera follows a newly loaded point, not later pages of companies.
  }, [map, longitude, latitude]);

  return { selection, detail, error, loading, select, retry, loadMore };
}
