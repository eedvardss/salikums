"use client";
import type { MarketKind } from "@/lib/map-market";
import type { DealTarget } from "@/lib/map-property-deals";
import MapMarketContext from "./map-market-context";
import MapPropertyDeals from "./map-property-deals";
import { PropertySection, ui } from "./map-property-ui";

/**
 * "Darījumi": this object's registered sales (or the date since which there are none),
 * then the median of nearby sales with its range, with the nearby list behind a disclosure.
 */
export default function MapPropertyTrade({
  kind,
  reference,
  market,
}: {
  kind: DealTarget;
  reference: string;
  market: {
    lng: number;
    lat: number;
    kind: MarketKind;
    useCode?: string;
  } | null;
}) {
  return (
    <PropertySection title="Darījumi" anchor="deals">
      <p className={ui.sub3}>
        {kind === "building" ? "Šī ēka" : "Šī zemes vienība"}
      </p>
      <MapPropertyDeals kind={kind} reference={reference} />
      {market && <MapMarketContext {...market} />}
    </PropertySection>
  );
}
