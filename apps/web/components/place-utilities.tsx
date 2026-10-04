"use client";
import { MapInfoItem } from "./map-info";

import { useEffect, useState } from "react";
import { ArrowUpRight, ChevronRight, Droplets, Flame } from "lucide-react";
import MapHoverSurface from "./map-hover-surface";
import styles from "./place-utilities.module.css";

type Tariff = {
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
type Debt = {
  stale?: boolean;
  provider: string;
  amount: number;
  asOf: string;
  address: string;
  sourceUrl: string;
  kind: "reported-debt" | "repayment-agreement";
  repaymentDelayed?: boolean;
};
type UtilityData = { tariffs: Tariff[]; debts: Debt[] };
const money = new Intl.NumberFormat("lv-LV", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
function dateLabel(value: string) {
  return new Intl.DateTimeFormat("lv-LV").format(
    new Date(value.slice(0, 10) + "T12:00:00Z"),
  );
}

/** Source facts only; missing coverage must never imply a zero bill or debt. */
export default function PlaceUtilities({
  address,
}: {
  address?: string | null;
}) {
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
  const data = loaded && loaded.address === address ? loaded.data : null;
  if (!data || (!data.tariffs.length && !data.debts.length)) return null;

  return (
    <section className={styles.section} aria-label="Komunālie pakalpojumi">
      <h3>Komunālie pakalpojumi</h3>
      <MapHoverSurface className={styles.rows} itemSelector="summary">
        {data.tariffs.map((tariff) => (
          <details key={tariff.id} className={styles.row}>
            <summary>
              <Flame size={17} aria-hidden="true" />
              <span>
                <strong>{money.format(tariff.tariff)} €/MWh</strong>
                <small>Teritorijas siltuma tarifs · {tariff.territory}</small>
              </span>
              <ChevronRight size={15} aria-hidden="true" />
            </summary>
            <div className={styles.body}>
              {tariff.stale && (
                <p>Pēdējie pārbaudītie dati — avots pašlaik nav sasniedzams.</p>
              )}
              <dl>
                <div>
                  <dt>Piegādātājs</dt>
                  <dd>{tariff.provider}</dd>
                </div>
                <div>
                  <dt>PVN</dt>
                  <dd>
                    {tariff.vat === "excluded"
                      ? "Nav iekļauts"
                      : "Avotā nav precizēts"}
                  </dd>
                </div>
                <div>
                  <dt>Avota atjauninājums</dt>
                  <dd>{dateLabel(tariff.sourceUpdatedAt)}</dd>
                </div>
              </dl>
              <MapInfoItem
                title={`Siltuma tarifs · ${tariff.territory}`}
                order={70}
              >
                <p>
                  Teritorijas tarifs. Šīs ēkas pieslēgums centralizētajai
                  apkurei nav apstiprināts; rēķins atkarīgs no patēriņa.
                </p>
                <a
                  href={tariff.decisionUrl || tariff.sourceUrl}
                  target="_blank"
                  rel="noreferrer"
                >
                  SPRK · {tariff.decisionUrl ? "tarifa lēmums" : "tarifu karte"}
                  <ArrowUpRight size={13} aria-hidden="true" />
                </a>
              </MapInfoItem>
            </div>
          </details>
        ))}
        {data.debts.map((debt) => (
          <details
            key={`${debt.provider}-${debt.sourceUrl}`}
            className={styles.row}
          >
            <summary>
              {debt.provider === "Rīgas ūdens" ? (
                <Droplets size={17} aria-hidden="true" />
              ) : (
                <Flame size={17} aria-hidden="true" />
              )}
              <span>
                <strong>{money.format(debt.amount)} €</strong>
                <small>
                  {debt.provider} ·{" "}
                  {debt.kind === "repayment-agreement"
                    ? "vienošanās atlikums"
                    : "ēkas parāds"}{" "}
                  uz {dateLabel(debt.asOf)}
                </small>
              </span>
              <ChevronRight size={15} aria-hidden="true" />
            </summary>
            <div className={styles.body}>
              {debt.stale && (
                <p>Pēdējie pārbaudītie dati — avots pašlaik nav sasniedzams.</p>
              )}
              <dl>
                <div>
                  <dt>Adrese avotā</dt>
                  <dd>{debt.address}</dd>
                </div>
              </dl>
              {debt.kind === "repayment-agreement" && (
                <p>
                  Atlikums saskaņā ar noslēgto maksājumu grafiku.
                  {debt.repaymentDelayed
                    ? " Avotā atzīmēts maksājumu kavējums."
                    : ""}
                </p>
              )}
              <MapInfoItem title={`Ēkas parāds · ${debt.provider}`} order={75}>
                <p>
                  Visas ēkas kopējais parāds publicētajā datumā. Tas nav
                  konkrēta dzīvokļa, iedzīvotāja vai šajā adresē reģistrēta
                  uzņēmuma parāds.
                </p>
                {debt.provider === "Rīgas Siltums" && (
                  <p>Kārtējā mēneša rēķins nav iekļauts.</p>
                )}
                <a href={debt.sourceUrl} target="_blank" rel="noreferrer">
                  {debt.provider} · publicētais pārskats
                  <ArrowUpRight size={13} aria-hidden="true" />
                </a>
              </MapInfoItem>
            </div>
          </details>
        ))}
      </MapHoverSurface>
    </section>
  );
}
