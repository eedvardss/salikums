import Link from "next/link";
import { type Plan, planFacts } from "@shared/lib/plans";
import { LedgerRow, RowWarning } from "../ledger/ledger";

export const planLinks = (item: Plan) => [
  { href: item.source_url, label: "CFLA avots" },
];

/** One planned procurement and the project it belongs to. */
export default function PlanRow({
  item,
  rowProps,
}: {
  item: Plan;
  rowProps: object;
}) {
  return (
    <LedgerRow
      title={item.subject}
      href={item.project && `/projects/${item.project.id}`}
      meta={
        <>
          <span>{item.project?.name || item.project_number}</span>
          <PlanRecipient item={item} />
          {item.procedure && <span>{item.procedure}</span>}
          {item.date_state === "date_passed" && (
            <RowWarning>Plānotais datums pagājis</RowWarning>
          )}
          {item.match_reason && <span>{item.match_reason}</span>}
        </>
      }
      details={{
        label: "Plāna detaļas",
        facts: planFacts(item),
        links: planLinks(item),
      }}
      rowProps={rowProps}
    />
  );
}

export function PlanRecipient({ item }: { item: Plan }) {
  const recipient = item.project?.recipient;
  if (!recipient) return null;
  return (
    <Link href={`/company/${recipient.registration_number}`}>
      {recipient.name}
    </Link>
  );
}
