/** One CPV market (/procurement/market), from IUB result notices. */

export type MarketParty = {
  registration_number: string | null;
  name: string;
  parts: number;
  amount: number;
  share: number | null;
  linked?: boolean;
};

export type ProcurementMarketData = {
  available: boolean;
  cpv: string;
  label: string | null;
  from_year?: number;
  years?: { year: number; parts: number; frameworks: number; amount: number }[];
  total_amount?: number;
  total_parts?: number;
  suppliers?: MarketParty[];
  top5_share?: number | null;
  buyers?: MarketParty[];
  competition?: {
    parts: number;
    average_offers: number | null;
    single_offer_share: number | null;
  };
  open_tenders?: number;
  children: { code: string; label: string | null; parts: number }[];
  note?: string;
};

export type MarketOptions = {
  divisions: { code: string; label: string | null; parts: number }[];
};

/** The company page of a buyer or supplier; null when it is not in our register copy. */
export const partyHref = (party: MarketParty) =>
  party.registration_number && party.linked !== false
    ? `/company/${party.registration_number}`
    : null;
