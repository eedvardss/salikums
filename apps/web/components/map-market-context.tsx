"use client";
import { MapInfoItem } from "./map-info";

import { useEffect, useState } from "react";
import {
  parseMarketContext,
  type MarketContext,
  type MarketKind,
} from "../lib/map-market";
import styles from "./map-property-values.module.css";
import { Disclosure, SourceLine, ui } from "./map-property-ui";
import { formatDate } from "@/lib/map-format";

const price = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 });
const money = new Intl.NumberFormat("lv-LV", {
  style: "currency",
  currency: "EUR",
  maximumFractionDigits: 0,
});
const names = {
  land: "Zemes darījumi tuvumā",
  house: "Māju darījumi tuvumā",
  apartment: "Dzīvokļu darījumi tuvumā",
};
export default function MapMarketContext({
  lng,
  lat,
  kind,
  useCode = "",
}: {
  lng: number;
  lat: number;
  kind: MarketKind;
  useCode?: string;
}) {
  const key = `${lng}:${lat}:${kind}:${useCode}`;
  const [state, setState] = useState<{
    key: string;
    data?: MarketContext;
    error?: boolean;
  }>({ key: "" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    const timeout = window.setTimeout(() => controller.abort(), 25_000);
    setState({ key });
    const params = new URLSearchParams({
      lng: String(lng),
      lat: String(lat),
      kind,
      useCode,
    });
    fetch(`/api/v1/map/market-context?${params}`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error("Market unavailable");
        return parseMarketContext(await response.json(), kind, useCode);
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
  }, [lng, lat, kind, useCode, key, attempt]);
  const current = state.key === key ? state : { key };
  const data = current.data;
  if (current.error)
    return (
      <p className={ui.status}>
        Darījumu dati apkārtnē nav pieejami.{" "}
        <button
          type="button"
          className={ui.more}
          onClick={() => setAttempt((n) => n + 1)}
        >
          Mēģināt vēlreiz
        </button>
      </p>
    );
  if (!data)
    return (
      <p className={ui.status} role="status">
        Ielādē apkārtnes darījumu cenas…
      </p>
    );
  if (!data.count) return null;
  return (
    <>
      <p className={ui.sub3}>{names[kind]}</p>
      {data.statistics && (
        <>
          <p className={ui.price}>
            <strong>{price.format(data.statistics.medianPriceM2)}</strong>
            <span>€/m² · mediāna</span>
          </p>
          <p className={ui.note}>
            Vidējie 50% darījumu:{" "}
            {price.format(data.statistics.middleHalfLowM2)}–
            {price.format(data.statistics.middleHalfHighM2)} €/m²
          </p>
        </>
      )}
      <p className={ui.note}>
        {data.limited ? "Vismaz " : ""}
        {data.count} darījumi · {price.format(data.radiusM / 1000)} km · pēdējie
        3 gadi
      </p>
      <Disclosure lead={false} quiet title={`Skatīt darījumus · ${data.count}`}>
        <ul className={styles.sales}>
          {data.items.map((sale) => (
            <li className={styles.sale} key={sale.id}>
              <strong>{sale.address || sale.reference}</strong>
              <strong className={styles.amount}>
                {money.format(sale.amount)}
              </strong>
              <small className={styles.secondary}>
                {formatDate(sale.date)} · {price.format(sale.areaM2)} m² ·{" "}
                {price.format(sale.priceM2)} €/m² · {sale.distanceM} m
              </small>
            </li>
          ))}
        </ul>
        {data.count > data.items.length && (
          <p>
            Parādīti {data.items.length} jaunākie darījumi no {data.count}.
          </p>
        )}
      </Disclosure>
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
          Periods {formatDate(data.period.from)}–{formatDate(data.period.to)}{" "}
          {kind === "house"
            ? "Viena māja un viena zemes vienība darījumā."
            : kind === "land"
              ? "Viena zemes vienība darījumā."
              : "Viens dzīvoklis darījumā."}{" "}
          Tikai pilnas īpašumtiesības; darījumu ID skaitīti vienreiz.
          {useCode && <> Lietošanas mērķis: {useCode}.</>}
        </p>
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
            50% diapazons ir darījumu cenu pirmā un trešā kvartile. Atšķirīgs
            stāvoklis, platība un pārdošanas apstākļi var būtiski ietekmēt cenu.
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
    </>
  );
}
