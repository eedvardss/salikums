"use client";
import { useEffect, useRef, useState } from "react";
import * as maplibre from "maplibre-gl";
import {
  cachedPrices,
  CELL_SIZE_TEXT,
  formatWhole,
  isPriceKind,
  loadPrices,
  PRICE_KINDS,
  PRICE_LAYER,
  removePrices,
  showPrices,
  type PriceData,
  type PriceKind,
} from "@shared/lib/map-prices";
import MapPriceControl from "./map-price-control";
import styles from "./map-prices.module.css";

const LOADING = "Ielādē darījumu cenas…";
const FAILED = "Cenu datus neizdevās ielādēt.";

/** The price map's switch and property kind, restored from and kept in the URL. */
function usePriceSelection() {
  const [enabled, setEnabled] = useState(false);
  const [kind, setKind] = useState<PriceKind>("apartment");
  const [restored, setRestored] = useState(false);
  useEffect(() => {
    const value = new URLSearchParams(window.location.search).get("prices");
    if (value && isPriceKind(value)) {
      setKind(value);
      setEnabled(true);
    }
    setRestored(true);
  }, []);
  useEffect(() => {
    if (!restored) return;
    const url = new URL(window.location.href);
    if (enabled) url.searchParams.set("prices", kind);
    else url.searchParams.delete("prices");
    window.history.replaceState(null, "", url.pathname + url.search);
  }, [enabled, kind, restored]);
  return { enabled, setEnabled, kind, setKind };
}

function pricePopupBody(
  cell: Record<string, unknown>,
  kind: PriceKind,
): HTMLElement {
  const line = (tag: "span" | "strong" | "p" | "small", text: string) => {
    const element = document.createElement(tag);
    element.textContent = text;
    return element;
  };
  const body = document.createElement("div");
  body.className = styles.popup;
  body.append(
    line("span", `${PRICE_KINDS[kind]} · mediāna`),
    line("strong", `${formatWhole(Number(cell.median))} €/m²`),
    line(
      "p",
      `${formatWhole(Number(cell.count))} darījumi · ${CELL_SIZE_TEXT}`,
    ),
    line("small", `${cell.from} — ${cell.to}`),
  );
  return body;
}

/** The price map: median sale price per 1 km cell, its control and click popup. */
export function useMapPrices(map: maplibre.Map | null) {
  const { enabled, setEnabled, kind, setKind } = usePriceSelection();
  const [data, setData] = useState<PriceData | null>(null);
  const [status, setStatus] = useState("");
  const [attempt, setAttempt] = useState(0);
  const popup = useRef<maplibre.Popup | null>(null);

  useEffect(() => {
    popup.current?.remove();
    if (!enabled) {
      setStatus("");
      return;
    }
    const cached = cachedPrices(kind);
    if (cached) {
      setData(cached);
      setStatus("");
      return;
    }
    let disposed = false;
    setStatus(LOADING);
    void loadPrices(kind)
      .then((loaded) => {
        if (!disposed) {
          setData(loaded);
          setStatus("");
        }
      })
      .catch(() => {
        if (!disposed) setStatus(FAILED);
      });
    return () => {
      disposed = true;
    };
  }, [enabled, kind, attempt]);

  // Keep the same 1 km cells at every zoom; camera moves do not change
  // the sample, request data or replace the installed source.
  useEffect(() => {
    if (map && data) showPrices(map, data, enabled);
  }, [map, enabled, data]);

  useEffect(() => {
    if (!map || !enabled || !data) return;
    const click = (event: maplibre.MapMouseEvent) => {
      if (
        (event.originalEvent as MouseEvent & { priceMapSkip?: boolean })
          .priceMapSkip
      )
        return;
      const cell = map.queryRenderedFeatures(event.point, {
        layers: [PRICE_LAYER],
      })[0]?.properties;
      if (!cell) return;
      popup.current?.remove();
      popup.current = new maplibre.Popup({ maxWidth: "280px" })
        .setLngLat(event.lngLat)
        .setDOMContent(pricePopupBody(cell, data.metadata.kind))
        .addTo(map);
    };
    map.on("click", click);
    return () => {
      map.off("click", click);
      popup.current?.remove();
    };
  }, [map, enabled, data]);

  useEffect(
    () => () => {
      if (map) removePrices(map);
    },
    [map],
  );

  const control = (
    <MapPriceControl
      enabled={enabled}
      kind={kind}
      data={data}
      status={status}
      onEnabledChange={setEnabled}
      onKindChange={setKind}
      onRetry={
        status === FAILED
          ? () => setAttempt((previous) => previous + 1)
          : undefined
      }
    />
  );
  return {
    control,
    enabled,
    show: () => setEnabled(true),
    clear: () => setEnabled(false),
  };
}
