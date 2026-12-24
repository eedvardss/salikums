"use client";
import { useState } from "react";
import { ArrowLeftRight } from "lucide-react";
import type { DealTarget } from "@shared/lib/map-property-deals";
import {
  MarketSales,
  MarketSources,
  useMarketContext,
  type MarketQuery,
} from "./map-market-context";
import {
  PropertyDealList,
  PropertyDealSources,
  dealsMedian,
  usePropertyDeals,
} from "./map-property-deals";
import { PropertySection, Stats, ui } from "./map-property-ui";

const whole = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 0 });
const NEARBY = {
  land: "Zeme apkārtnē",
  house: "Mājas apkārtnē",
  apartment: "Dzīvokļi apkārtnē",
} as const;

/**
 * "Darījumi": the object's own median beside the nearby median, then its sales as compact
 * rows (parties and shares on expand), then the nearby sales behind a disclosure.
 */
export default function MapPropertyTrade({
  kind,
  reference,
  market,
}: {
  kind: DealTarget;
  reference: string;
  market: MarketQuery | null;
}) {
  const [unit, setUnit] = useState("");
  const deals = usePropertyDeals(kind, reference, unit);
  const nearby = useMarketContext(market);
  const own = deals.data && !unit ? dealsMedian(deals.data) : null;
  const near = nearby.data?.statistics;
  const subject = kind === "building" ? "Šajā ēkā" : "Šajā zemē";
  return (
    <PropertySection title="Darījumi" icon={ArrowLeftRight}>
      {(own || near) && (
        <Stats
          items={[
            own && {
              label: subject,
              value: whole.format(own.value),
              unit: "€/m²",
              hint: `mediāna · ${own.count} darīj. · ${own.period}`,
            },
            near &&
              market && {
                label: NEARBY[market.kind],
                value: whole.format(near.medianPriceM2),
                unit: "€/m²",
                hint: `mediāna · ${nearby.data!.count} darīj. · 1 km · 3 g.`,
              },
          ]}
        />
      )}
      {deals.error ? (
        <p className={ui.status}>
          Darījumu vēsture nav pieejama.{" "}
          <button type="button" className={ui.more} onClick={deals.retry}>
            Mēģināt vēlreiz
          </button>
        </p>
      ) : !deals.data ? (
        <p className={ui.status} role="status">
          Ielādē darījumus…
        </p>
      ) : (
        <>
          <PropertyDealList
            data={deals.data}
            kind={kind}
            unit={unit}
            onUnit={setUnit}
          />
          <PropertyDealSources data={deals.data} />
        </>
      )}
      {nearby.error && (
        <p className={ui.status}>
          Darījumi apkārtnē nav pieejami.{" "}
          <button type="button" className={ui.more} onClick={nearby.retry}>
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      {nearby.data && market && nearby.data.count > 0 && (
        <>
          <MarketSales data={nearby.data} />
          <MarketSources
            data={nearby.data}
            kind={market.kind}
            useCode={market.useCode}
          />
        </>
      )}
    </PropertySection>
  );
}
