import { number, plural } from "@shared/lib/format";
import { percent } from "@shared/lib/procurement";
import { eurShort } from "@shared/lib/procurement-extras";
import type {
  MarketParty,
  ProcurementMarketData,
} from "@shared/lib/procurement-market";
import Figures from "../figures";
import RankingList from "../ranking-list";
import SideSection from "../workbench/side-section";

const contractParts = (count: number) =>
  `${number(count)} ${plural(count, "līguma daļa", "līguma daļas")}`;

/** Total value, competition and concentration of the area. */
export function MarketSummary({ market }: { market: ProcurementMarketData }) {
  const { competition, top5_share: top5 } = market;
  const lastYear = market.years?.at(-1)?.year;
  return (
    <Figures
      figures={[
        {
          label:
            market.from_year && lastYear
              ? `Līgumcena ${market.from_year}.–${lastYear}. gadā`
              : "Līgumcena",
          value: eurShort(market.total_amount ?? 0),
          note: contractParts(market.total_parts ?? 0),
        },
        {
          label: "Piedāvājumi uz daļu",
          value:
            competition?.average_offers != null
              ? number(competition.average_offers, 1)
              : null,
          note: "vidēji",
        },
        {
          label: "Viens piedāvājums",
          value:
            competition?.single_offer_share != null
              ? percent(competition.single_offer_share)
              : null,
          note: "no līguma daļām",
        },
        {
          label: "5 lielākie piegādātāji",
          value: top5 != null && top5 <= 1 ? percent(top5) : null,
          note: "no līgumcenas",
        },
      ]}
    />
  );
}

export function MarketYears({
  years,
}: {
  years: NonNullable<ProcurementMarketData["years"]>;
}) {
  return (
    <RankingList
      rows={years.map((year) => ({
        key: String(year.year),
        name: year.year,
        detail:
          contractParts(year.parts) +
          (year.frameworks > 0
            ? ` · ${number(year.frameworks)} ${plural(year.frameworks, "vispārīgā vienošanās", "vispārīgās vienošanās")}`
            : ""),
        amount: year.amount,
        figure: eurShort(year.amount),
      }))}
    />
  );
}

/** The main suppliers and buyers, with their part of the area's total. */
export function LargestParties({ market }: { market: ProcurementMarketData }) {
  return (
    <>
      <Parties title="Lielākie piegādātāji" parties={market.suppliers} />
      <Parties title="Lielākie pasūtītāji" parties={market.buyers} />
    </>
  );
}

function Parties({
  title,
  parties,
}: {
  title: string;
  parties?: MarketParty[];
}) {
  if (!parties?.length) return null;
  return (
    <SideSection title={title}>
      <p>Līgumcena un daļa no jomas kopsummas</p>
      <RankingList
        rows={parties.map((party) => ({
          key: `${party.registration_number}-${party.name}`,
          name: party.name,
          href:
            party.registration_number && party.linked !== false
              ? `/company/${party.registration_number}`
              : null,
          detail: contractParts(party.parts),
          amount: party.amount,
          figure: eurShort(party.amount),
          share: party.share !== null ? percent(party.share) : null,
        }))}
      />
    </SideSection>
  );
}
