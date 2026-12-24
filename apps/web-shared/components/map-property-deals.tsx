"use client";
import { useEffect, useState } from "react";
import { MapInfoItem } from "./map-info";
import { formatDate } from "@shared/lib/map-format";
import Select from "./select";
import {
  objectCore,
  objectExtra,
  parsePropertyDeals,
  partyLabel,
  priceM2Text,
  type DealTarget,
  type PropertyDeal,
  type PropertyDeals,
} from "../lib/map-property-deals";
import { Detail, SourceLine, ui } from "./map-property-ui";
import styles from "@design/map-property-deals.module.css";

const money = new Intl.NumberFormat("lv-LV", {
  style: "currency",
  currency: "EUR",
  maximumFractionDigits: 0,
});
const PAGE = 4;

/** Every recorded VZD sale of this building or parcel (optionally one unit), newest first. */
export function usePropertyDeals(
  kind: DealTarget,
  reference: string,
  unit: string,
) {
  const key = `${kind}/${reference}/${unit}`;
  const [state, setState] = useState<{
    key: string;
    data?: PropertyDeals;
    error?: boolean;
  }>({ key: "" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setState({ key });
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
  return {
    data: current.data,
    error: Boolean(current.error),
    retry: () => setAttempt((n) => n + 1),
  };
}

/** The object's own median: recent single-object sales, else all of them. */
export function dealsMedian(data: PropertyDeals) {
  const recent = data.summary.recent;
  if (recent.medianPriceM2 != null)
    return { value: recent.medianPriceM2, count: recent.count, period: "3 g." };
  const all = data.summary.all;
  if (all.medianPriceM2 != null)
    return {
      value: all.medianPriceM2,
      count: all.count,
      period: data.source.datasets[0]?.from
        ? `kopš ${data.source.datasets[0].from.slice(0, 4)}`
        : "visi",
    };
  return null;
}

function DealRow({ deal }: { deal: PropertyDeal }) {
  const single = deal.objects.length === 1 ? deal.objects[0] : null;
  const label =
    deal.objectCount > 1
      ? (deal.composition ?? `${deal.objectCount} objekti`)
      : (single?.label ?? deal.propertyType ?? "Darījums");
  const core = single ? objectCore(single) : "";
  const extras = deal.objects
    .map((item) =>
      [
        deal.objects.length > 1 ? item.label : "",
        objectCore(item),
        objectExtra(item),
      ]
        .filter(Boolean)
        .join(" · "),
    )
    .filter(Boolean);
  return (
    <li>
      <details className={styles.row}>
        <summary className={styles.deal}>
          <span className={styles.what}>
            {label}
            {core && <span className={styles.core}> · {core}</span>}
          </span>
          <strong className={styles.amount}>
            {deal.amount != null ? money.format(deal.amount) : "—"}
          </strong>
          <span className={styles.meta}>{formatDate(deal.date)}</span>
          <span className={styles.unit}>{priceM2Text(deal.priceM2)}</span>
        </summary>
        <div className={styles.more}>
          <Detail
            rows={[
              { label: "Pārdevējs", value: partyLabel(deal.seller) },
              { label: "Pircējs", value: partyLabel(deal.buyer) },
              {
                label: deal.objects.length > 1 ? "Objekti" : "Objekts",
                value: extras.length ? (
                  <>
                    {extras.map((line, index) => (
                      <span key={index}>
                        {index > 0 && <br />}
                        {line}
                      </span>
                    ))}
                  </>
                ) : (
                  single?.type
                ),
              },
              {
                label: "Summa",
                value:
                  deal.objectCount > 1
                    ? `par visu darījumu${
                        deal.objectCount > deal.objects.length
                          ? `; šeit ${deal.objects.length} no ${deal.objectCount} objektiem`
                          : ""
                      }`
                    : "",
              },
            ]}
          />
        </div>
      </details>
    </li>
  );
}

/** The object's own sales, with a unit filter when the building has several. */
export function PropertyDealList({
  data,
  kind,
  unit,
  onUnit,
}: {
  data: PropertyDeals;
  kind: DealTarget;
  unit: string;
  onUnit: (unit: string) => void;
}) {
  const [shown, setShown] = useState(PAGE);
  const period = data.source.datasets[0];
  if (!data.count && !unit)
    return (
      <p className={ui.status}>
        Nav reģistrētu pirkuma darījumu{" "}
        {kind === "building" ? "šajā ēkā" : "ar šo zemi"}
        {period?.from ? ` kopš ${formatDate(period.from)}` : "."}
      </p>
    );
  return (
    <>
      {data.units.length > 1 && (
        <div className={styles.filter}>
          <Select
            label="Objekts"
            value={unit || "all"}
            onValueChange={(value) => {
              setShown(PAGE);
              onUnit(value === "all" ? "" : value);
            }}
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
        {data.deals.slice(0, shown).map((deal) => (
          <DealRow key={`${deal.id}-${deal.date}`} deal={deal} />
        ))}
      </ul>
      {shown < data.deals.length && (
        <button
          type="button"
          className={ui.more}
          onClick={() => setShown((n) => n + 20)}
        >
          Rādīt vēl · {data.deals.length - shown}
        </button>
      )}
      {data.limited && (
        <p className={ui.note}>
          Parādīti {data.deals.length} jaunākie no {data.count}. Izvēlies
          objektu, lai redzētu tā vēsturi.
        </p>
      )}
    </>
  );
}

/** Method and datasets of the object's own sales, for "Avoti un aprēķini". */
export function PropertyDealSources({ data }: { data: PropertyDeals }) {
  const period = data.source.datasets[0];
  return (
    <MapInfoItem
      title="Darījumi · VZD pirkuma darījumu vēsture"
      order={14}
      anchor="deals"
    >
      <p>
        VZD Nekustamā īpašuma tirgus datu bāzes pirkuma darījumi, kas reģistrēti
        zemesgrāmatā
        {period?.from && period.to
          ? ` (${formatDate(period.from)}–${formatDate(period.to)})`
          : ""}
        . Objekta dati atbilst stāvoklim darījuma brīdī.
      </p>
      <p>
        Katrs darījums parādīts vienreiz, arī ja tajā ir vairāki objekti; summa
        attiecas uz visu darījumu. €/m² un mediāna tikai darījumiem ar vienu
        veselu objektu
        {data.summary.basis === "flats" ? " (dzīvokļiem)" : ""}; mediānai vajag
        vismaz 3 darījumus. Tas nav īpašuma vērtējums.
      </p>
      <p>
        Pārdevējs un pircējs: avotā publicētais juridiskais statuss un
        organizācijas tips, bez vārdiem un kodiem.
      </p>
      {data.source.datasets.map((dataset) => (
        <SourceLine
          key={dataset.url}
          name={`VZD · ${dataset.name}`}
          url={dataset.url}
          licence="CC BY 4.0"
          dataDate={dataset.to ? formatDate(dataset.to) : undefined}
          publishedDate={
            dataset.modifiedAt ? formatDate(dataset.modifiedAt) : undefined
          }
        />
      ))}
    </MapInfoItem>
  );
}
