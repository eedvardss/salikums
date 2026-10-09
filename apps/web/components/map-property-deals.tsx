"use client";
import { useEffect, useState } from "react";
import { MapInfoItem } from "./map-info";
import { formatDate } from "@/lib/map-format";
import { plural } from "@/lib/format";
import Select from "./select";
import {
  objectFacts,
  parsePropertyDeals,
  partyLabel,
  type DealTarget,
  type PropertyDeals,
} from "../lib/map-property-deals";
import base from "./map-property-values.module.css";
import styles from "./map-property-deals.module.css";

const price = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 0 });
const money = new Intl.NumberFormat("lv-LV", {
  style: "currency",
  currency: "EUR",
  maximumFractionDigits: 0,
});
const PAGE = 8;

/** Every recorded VZD sale of this building or parcel, newest first.
 * Keyed by the parent per property, so the unit filter starts empty. */
export default function MapPropertyDeals({
  kind,
  reference,
}: {
  kind: DealTarget;
  reference: string;
}) {
  const [unit, setUnit] = useState("");
  const key = `${kind}/${reference}/${unit}`;
  const [state, setState] = useState<{
    key: string;
    data?: PropertyDeals;
    error?: boolean;
  }>({ key: "" });
  const [attempt, setAttempt] = useState(0);
  const [shown, setShown] = useState(PAGE);
  useEffect(() => {
    const controller = new AbortController();
    setState({ key });
    setShown(PAGE);
    const query = unit ? `?unit=${encodeURIComponent(unit)}` : "";
    fetch(`/api/v1/map/property-deals/${kind}/${reference}${query}`, {
      signal: AbortSignal.any([controller.signal, AbortSignal.timeout(12_000)]),
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("Deals unavailable");
        return parsePropertyDeals(await response.json(), kind, reference);
      })
      .then((data) => {
        if (!controller.signal.aborted) setState({ key, data });
      })
      .catch(() => {
        if (!controller.signal.aborted) setState({ key, error: true });
      });
    return () => controller.abort();
  }, [kind, reference, unit, key, attempt]);
  const current = state.key === key ? state : { key };
  const data = current.data;
  const title = kind === "building" ? "Darījumi ēkā" : "Darījumi ar zemi";
  if (current.error)
    return (
      <p className={base.error}>
        Darījumu vēsture nav pieejama.{" "}
        <button type="button" onClick={() => setAttempt((n) => n + 1)}>
          Mēģināt vēlreiz
        </button>
      </p>
    );
  if (!data)
    return (
      <p className={base.note} role="status">
        Ielādē darījumu vēsturi…
      </p>
    );
  const period = data.source.datasets[0];
  const median =
    data.summary.recent.medianPriceM2 != null
      ? { ...data.summary.recent, label: "pēdējie 3 gadi" }
      : data.summary.all.medianPriceM2 != null
        ? {
            ...data.summary.all,
            label: period?.from ? `kopš ${period.from.slice(0, 4)}` : "visi",
          }
        : null;
  return (
    <section className={base.section} aria-label={title}>
      <h2>{title}</h2>
      {!data.count && !unit ? (
        <p className={base.meta}>
          VZD nav reģistrētu pirkuma darījumu
          {period?.from ? ` kopš ${formatDate(period.from)}` : "."}
        </p>
      ) : (
        <>
          {median && !unit && (
            <>
              <p className={base.price}>
                <strong>{price.format(median.medianPriceM2!)}</strong>
                <span>
                  €/m² ·{" "}
                  {data.summary.basis === "flats"
                    ? "dzīvokļu mediāna"
                    : "mediāna"}
                </span>
              </p>
              <p className={base.meta}>
                {median.label} · {median.count}{" "}
                {plural(median.count, "darījums", "darījumi")} ar vienu veselu
                objektu
              </p>
            </>
          )}
          {data.units.length > 1 && (
            <div className={styles.filter}>
              <Select
                label="Objekts"
                value={unit || "all"}
                onValueChange={(value) => setUnit(value === "all" ? "" : value)}
                options={[
                  {
                    value: "all",
                    label: `Visi objekti · ${data.units.reduce((n, u) => n + u.count, 0)}`,
                  },
                  ...data.units.map((item) => ({
                    value: item.reference,
                    label: `${item.label} · ${item.count}`,
                  })),
                ]}
              />
            </div>
          )}
          <ul className={styles.deals}>
            {data.deals.slice(0, shown).map((deal) => {
              const single = deal.objects.length === 1 ? deal.objects[0] : null;
              const label =
                deal.objectCount > 1
                  ? (deal.composition ?? `${deal.objectCount} objekti`)
                  : (single?.label ?? deal.propertyType ?? "Darījums");
              return (
                <li className={styles.deal} key={`${deal.id}-${deal.date}`}>
                  <span className={styles.date}>{formatDate(deal.date)}</span>
                  <strong className={styles.amount}>
                    {deal.amount != null ? money.format(deal.amount) : "—"}
                  </strong>
                  <span className={styles.what}>
                    {label}
                    {single?.type && single.type !== "Zeme" && (
                      <small> · {single.type}</small>
                    )}
                  </span>
                  {deal.objects.map((item, index) => (
                    <small
                      className={styles.facts}
                      key={`${item.reference ?? "land"}-${index}`}
                    >
                      {deal.objects.length > 1 && <b>{item.label}: </b>}
                      {objectFacts(
                        item,
                        deal.objects.length === 1 ? deal.priceM2 : null,
                      ) || item.type}
                    </small>
                  ))}
                  {deal.objectCount > 1 && (
                    <small className={styles.facts}>
                      Summa par visu darījumu
                      {deal.objectCount > deal.objects.length
                        ? `; šeit ${deal.objects.length} no ${deal.objectCount}`
                        : ""}
                      .
                    </small>
                  )}
                  <small className={styles.parties}>
                    {partyLabel(deal.seller)} → {partyLabel(deal.buyer)}
                  </small>
                </li>
              );
            })}
          </ul>
          {shown < data.deals.length && (
            <button
              type="button"
              className={base.more}
              onClick={() => setShown((n) => n + 20)}
            >
              Rādīt vēl · {data.deals.length - shown}
            </button>
          )}
          {data.limited && (
            <p className={base.note}>
              Parādīti {data.deals.length} jaunākie no {data.count}. Izvēlies
              objektu, lai redzētu tā vēsturi.
            </p>
          )}
        </>
      )}
      <p className={styles.source}>
        Avots: VZD ·{" "}
        {data.source.datasets.map((dataset, index) => (
          <span key={dataset.url}>
            {index > 0 && "; "}
            <a href={dataset.url} target="_blank" rel="noreferrer">
              {dataset.name}
            </a>
            {dataset.to && <> · dati līdz {formatDate(dataset.to)}</>}
            {dataset.modifiedAt && (
              <>, publicēti {formatDate(dataset.modifiedAt)}</>
            )}
          </span>
        ))}{" "}
        ·{" "}
        <a
          href="https://creativecommons.org/licenses/by/4.0/"
          target="_blank"
          rel="noreferrer"
        >
          CC BY 4.0
        </a>
      </p>
      <MapInfoItem title="Darījumu vēsture · avots un atlase" order={39}>
        <p>
          VZD Nekustamā īpašuma tirgus datu bāzes pirkuma darījumi, kas
          reģistrēti zemesgrāmatā
          {period?.from && period.to
            ? ` (${formatDate(period.from)}–${formatDate(period.to)})`
            : ""}
          . Objekta dati atbilst stāvoklim darījuma brīdī.
        </p>
        <p>
          Katrs darījums parādīts vienreiz, arī ja tajā ir vairāki objekti;
          summa attiecas uz visu darījumu. €/m² un mediāna tikai darījumiem ar
          vienu veselu objektu; mediānai vajag vismaz 3 darījumus. Tas nav
          īpašuma vērtējums.
        </p>
        <p>
          Pārdevējs → pircējs: avotā publicētais juridiskais statuss un
          organizācijas tips, bez vārdiem un kodiem.
        </p>
      </MapInfoItem>
    </section>
  );
}
