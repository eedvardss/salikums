"use client";

import Link from "next/link";
import { ArrowLeft, ArrowRight } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { number } from "@shared/lib/format";
import type {
  MarketOptions,
  ProcurementMarketData,
} from "@shared/lib/procurement-market";
import { useFetched } from "@design/company-tab-ui";
import ProcurementHeader from "./procurement-header";
import { MarketFigures, MarketSummary } from "./procurement-market-figures";
import {
  Facet,
  RailLinks,
  SectionLayout,
  sectionStyles as s,
} from "./section-ui";

/** Construction, shown until another area is chosen. */
const defaultCpv = "45";
const cpvFromUrl = (value: string | null) =>
  value && /^[0-9]{2,5}$/.test(value) ? value : defaultCpv;

/** One CPV market from IUB result notices: value per year, competition, main suppliers and buyers. */
export default function ProcurementMarket() {
  const params = useSearchParams();
  const router = useRouter();
  const cpv = cpvFromUrl(params.get("cpv"));
  const division = cpv.slice(0, 2);
  const openArea = (code: string) =>
    router.push(`/procurement/market?cpv=${code}`, { scroll: false });
  const options = useFetched<MarketOptions>(
    "/api/v1/procurement/market/options",
    "Jomu sarakstu neizdevās ielādēt.",
  );
  const { data, error, retry } = useFetched<ProcurementMarketData>(
    `/api/v1/procurement/market?cpv=${cpv}`,
    "Tirgus pārskatu neizdevās ielādēt.",
  );
  const market = data && data.cpv === cpv ? data : null;
  const divisions = [...(options.data?.divisions || [])].sort(
    (a, b) => b.parts - a.parts,
  );

  const rail = (
    <>
      <Facet
        title="CPV joma"
        value={division}
        onChange={openArea}
        options={divisions.map(({ code, label, parts }) => ({
          value: code,
          label: label || `CPV ${code}`,
          title: `CPV ${code}${label ? ` · ${label}` : ""}`,
          count: parts,
        }))}
      />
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
            <WiderAreas cpv={cpv} onOpen={openArea} />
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

/** The CPV levels above this one: 45233 → 45, 452, 4523. */
function WiderAreas({
  cpv,
  onOpen,
}: {
  cpv: string;
  onOpen: (code: string) => void;
}) {
  const codes = [2, 3, 4, 5]
    .filter((length) => length < cpv.length)
    .map((length) => cpv.slice(0, length));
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
