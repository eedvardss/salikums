import type { Profile } from "@shared/lib/types";
import { money, number } from "@shared/lib/format";
import {
  contractsText,
  procurementTotals,
  type ProcurementSide,
} from "@shared/lib/print-report";

/** Contracts on both sides of public procurement, and bidding activity. */
export function ProcurementSection({ data }: { data: Profile }) {
  const { supplier, buyer } = procurementTotals(
    data.sections.find((s) => s.id === "eis_contracts")?.rows || [],
  );
  const activity = data.procurement_activity;
  if (
    !supplier.contracts &&
    !buyer.contracts &&
    !activity?.open_tenders &&
    !activity?.bids &&
    !activity?.offer_lots
  )
    return null;
  return (
    <section>
      <h2>Publiskie iepirkumi</h2>
      <ul className="pr-list">
        <ContractSide role="Piegādātājs" side={supplier} />
        <ContractSide role="Pasūtītājs" side={buyer} />
        {activity?.open_tenders ? (
          <li>
            Atvērtie konkursi kā pasūtītājam: {number(activity.open_tenders)}
          </li>
        ) : null}
        {activity?.bids ? (
          <li>EIS piedāvājumi: {number(activity.bids)}</li>
        ) : null}
        {activity?.offer_lots ? (
          <li>Saņemtie piedāvājumi: {number(activity.offer_lots)} daļas</li>
        ) : null}
      </ul>
      <p className="pr-note">
        Avots: EIS un IUB atvērtie dati. Līgumi ar vairākām daļām skaitīti
        vienreiz.
      </p>
    </section>
  );
}

function ContractSide({ role, side }: { role: string; side: ProcurementSide }) {
  if (side.contracts === 0) return null;
  return (
    <li>
      {role}: {contractsText(side)}
      {side.eur !== null && `, norādīto EUR vērtību summa ${money(side.eur)}`}
      {side.unvalued > 0 && `; ${number(side.unvalued)} bez EUR vērtības`}
    </li>
  );
}
