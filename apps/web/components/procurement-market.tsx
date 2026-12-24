"use client";

import Link from "next/link";
import { ArrowLeft, ArrowRight } from "lucide-react";
import { number } from "@shared/lib/format";
import type { ProcurementMarketData } from "@shared/lib/procurement-market";
import { useProcurementMarket } from "@shared/components/procurement/use-procurement-market";
import ProcurementHeader from "./procurement-header";
import { MarketFigures, MarketSummary } from "./procurement-market-figures";
import {
  Facet,
  RailLinks,
  SectionLayout,
  sectionStyles as s,
} from "./section-ui";

/** One CPV market from IUB result notices: value per year, competition, main suppliers and buyers. */
export default function ProcurementMarket() {
  const {
    division,
    divisionChoice,
    widerAreas,
    openArea,
    market,
    error,
    retry,
  } = useProcurementMarket();

  const rail = (
    <>
      <Facet {...divisionChoice} />
      <RailLinks>
        <Link href={`/procurement/tenders?cpv=${division}`}>
          Atvērtie konkursi šajā jomā{" "}
          <ArrowRight size={13} aria-hidden="true" />
        </Link>
      </RailLinks>
    </>
  );

  return (
    <main id="main" className={`browse-page ${s.shell}`}>
      <ProcurementHeader view="market" />
      <SectionLayout rail={rail}>
        {error && (
          <p className={s.status}>
            {error}
            <button type="button" onClick={retry}>
              Mēģināt vēlreiz
            </button>
          </p>
        )}
        {!market && !error && (
          <p className={s.summary} role="status">
            <span>Ielādē tirgus pārskatu…</span>
          </p>
        )}
        {market && (
          <>
            <WiderAreas codes={widerAreas} onOpen={openArea} />
            <h2 className={`${s.summary} ${s.summaryWide}`}>
              {market.label || `CPV ${market.cpv}`}{" "}
              <span>· CPV {market.cpv}</span>
            </h2>
            {market.available && <MarketSummary market={market} />}
            <NarrowerAreas areas={market.children} onOpen={openArea} />
            {market.available ? (
              <MarketFigures market={market} />
            ) : (
              <p className={s.empty}>Šajā jomā IUB rezultātu paziņojumu nav.</p>
            )}
          </>
        )}
      </SectionLayout>
    </main>
  );
}

function WiderAreas({
  codes,
  onOpen,
}: {
  codes: string[];
  onOpen: (code: string) => void;
}) {
  if (!codes.length) return null;
  return (
    <nav className={s.trail} aria-label="CPV līmeņi">
      {codes.map((code) => (
        <button key={code} type="button" onClick={() => onOpen(code)}>
          <ArrowLeft size={13} aria-hidden="true" /> CPV {code}
        </button>
      ))}
    </nav>
  );
}

function NarrowerAreas({
  areas,
  onOpen,
}: {
  areas: ProcurementMarketData["children"];
  onOpen: (code: string) => void;
}) {
  if (!areas.length) return null;
  return (
    <section className={`${s.facet} ${s.columns}`} aria-label="Šaurākas jomas">
      <h2>Šaurākas jomas</h2>
      <ul>
        {areas.map((area) => (
          <li key={area.code}>
            <button type="button" onClick={() => onOpen(area.code)}>
              <span>{area.label || `CPV ${area.code}`}</span>
              <span className={s.count}>{number(area.parts)}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
