"use client";
import { useEffect, useState } from "react";
import { shortAddress, showHoverPoint } from "@shared/lib/map-hover-point";
import { MapInfoItem } from "./map-info";
import {
  parseMarketContext,
  type MarketContext,
  type MarketKind,
} from "../lib/map-market";
import { Disclosure, SourceLine, ui } from "./map-property-ui";
import { formatDate } from "@shared/lib/map-format";
import styles from "@design/map-property-deals.module.css";

const money = new Intl.NumberFormat("lv-LV", {
  style: "currency",
  currency: "EUR",
  maximumFractionDigits: 0,
});
const whole = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 0 });
const decimal = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 });

export type MarketQuery = {
  lng: number;
  lat: number;
  kind: MarketKind;
  useCode?: string;
};

/** Nearby comparable sales for one point and kind; `null` query skips the request. */
export function useMarketContext(query: MarketQuery | null) {
  const key = query
    ? `${query.lng}:${query.lat}:${query.kind}:${query.useCode ?? ""}`
    : "";
  const [state, setState] = useState<{
    key: string;
    data?: MarketContext;
    error?: boolean;
  }>({ key: "" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!query) return;
    const controller = new AbortController();
    let active = true;
    const timeout = window.setTimeout(() => controller.abort(), 25_000);
    setState({ key });
    const params = new URLSearchParams({
      lng: String(query.lng),
      lat: String(query.lat),
      kind: query.kind,
      useCode: query.useCode ?? "",
    });
    fetch(`/api/v1/map/market-context?${params}`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error("Market unavailable");
        return parseMarketContext(
          await response.json(),
          query.kind,
          query.useCode ?? "",
        );
      })
      .then((data) => {
        if (active) setState({ key, data });
      })
      .catch(() => {
        if (active) setState({ key, error: true });
      })
      .finally(() => window.clearTimeout(timeout));
    return () => {
      active = false;
      controller.abort();
      window.clearTimeout(timeout);
    };
    // The key carries every query field.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, attempt]);
  const current = state.key === key ? state : { key };
  return {
    data: current.data,
    error: Boolean(current.error),
    retry: () => setAttempt((n) => n + 1),
  };
}

/** The nearby sales behind a disclosure, newest first. */
export function MarketSales({ data }: { data: MarketContext }) {
  // A row unmounting while hovered must not leave its marker behind.
  useEffect(() => () => showHoverPoint(null), []);
  if (!data.items.length) return null;
  return (
    <Disclosure
      lead={false}
      quiet
      title={`Darījumi tuvumā · ${data.limited ? "vismaz " : ""}${data.count}`}
    >
      <ul className={styles.deals}>
        {data.items.map((sale) => (
          <li
            className={styles.deal}
            key={sale.id}
            tabIndex={sale.point ? 0 : undefined}
            onPointerEnter={() => sale.point && showHoverPoint(sale.point)}
            onPointerLeave={() => showHoverPoint(null)}
            onFocus={() => sale.point && showHoverPoint(sale.point)}
            onBlur={() => showHoverPoint(null)}
          >
            <span className={styles.what} title={sale.address || undefined}>
              {sale.address ? shortAddress(sale.address) : sale.reference}
            </span>
            <strong className={styles.amount}>
              {money.format(sale.amount)}
            </strong>
            <span className={styles.meta}>
              {formatDate(sale.date)} · {decimal.format(sale.areaM2)} m² ·{" "}
              {sale.distanceM} m
            </span>
            <span className={styles.unit}>
              {whole.format(sale.priceM2)} €/m²
            </span>
          </li>
        ))}
      </ul>
      {data.count > data.items.length && (
        <p>
          Parādīti {data.items.length} jaunākie no {data.count}.
        </p>
      )}
    </Disclosure>
  );
}

/** Method and source of the nearby median, for "Avoti un aprēķini". */
export function MarketSources({
  data,
  kind,
  useCode,
}: {
  data: MarketContext;
  kind: MarketKind;
  useCode?: string;
}) {
  return (
    <MapInfoItem
      title="Darījumi tuvumā · atlase un aprēķins"
      order={16}
      anchor="market"
    >
      <p className={ui.note}>
        {kind === "house"
          ? "Cena ietver māju un zemi; €/m² pēc ēkas platības."
          : kind === "apartment"
            ? "Apkārtnes dzīvokļu pirkumi."
            : useCode
              ? "Ar tādu pašu zemes lietošanas mērķi."
              : "Apkārtnes zemes pirkumi."}{" "}
        Nav šī īpašuma vērtējums.
      </p>
      <p>
        {decimal.format(data.radiusM / 1000)} km rādiusā, periods{" "}
        {formatDate(data.period.from)}–{formatDate(data.period.to)}.{" "}
        {kind === "house"
          ? "Viena māja un viena zemes vienība darījumā."
          : kind === "land"
            ? "Viena zemes vienība darījumā."
            : "Viens dzīvoklis darījumā."}{" "}
        Tikai pilnas īpašumtiesības; darījumu ID skaitīti vienreiz.
        {useCode && <> Lietošanas mērķis: {useCode}.</>}
      </p>
      {data.statistics && (
        <p>
          Vidējie 50% darījumu:{" "}
          {decimal.format(data.statistics.middleHalfLowM2)}–
          {decimal.format(data.statistics.middleHalfHighM2)} €/m² (pirmā un
          trešā kvartile).
        </p>
      )}
      {data.excluded.ownershipOrBundle > 0 && (
        <p>
          Izlaisti {data.excluded.ownershipOrBundle} ieraksti ar domājamām
          daļām, vairākiem objektiem vai nepilniem salīdzināšanas datiem.
        </p>
      )}
      {data.limited ? (
        <p>
          Avota atlase sasniedza robežu; kopējā statistika netiek aprēķināta.
        </p>
      ) : data.count < 5 ? (
        <p>Cenu kopsavilkumam vajadzīgi vismaz 5 atbilstoši darījumi.</p>
      ) : (
        <p>
          Atšķirīgs stāvoklis, platība un pārdošanas apstākļi var būtiski
          ietekmēt cenu.
        </p>
      )}
      <SourceLine
        name="VZD · tirgus darījumi"
        url={data.source.url}
        licence="CC BY 4.0"
        publishedDate={
          data.source.modifiedAt
            ? formatDate(data.source.modifiedAt)
            : undefined
        }
      />
    </MapInfoItem>
  );
}
