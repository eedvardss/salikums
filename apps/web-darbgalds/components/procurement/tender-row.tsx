import type { ReactNode } from "react";
import Link from "next/link";
import { date, number, plural } from "@shared/lib/format";
import {
  countdown,
  cpvText,
  tenderValue,
  type OpenTender,
} from "@shared/lib/procurement";
import { tenderFacts, tenderTitle } from "@shared/lib/tenders";
import { LedgerRow, RowValue, RowWarning } from "../ledger/ledger";

export const tenderLinks = (item: OpenTender) => [
  { href: item.eis_url, label: "EIS iepirkums" },
  { href: item.iub_url, label: "IUB paziņojums" },
];

/** One open tender: its deadline, title and buyer, and the published value. */
export default function TenderRow({
  item,
  showBuyer = true,
  showDate = false,
  reason,
  rowProps,
}: {
  item: OpenTender;
  showBuyer?: boolean;
  /** Show the deadline date and countdown, for lists not grouped by day. */
  showDate?: boolean;
  /** Why this tender is listed (a company's matching CPV history). */
  reason?: ReactNode;
  rowProps: object;
}) {
  const value = tenderValue(item.value);
  const left = countdown(item.days_left);
  return (
    <LedgerRow
      title={tenderTitle(item)}
      href={item.eis_url || item.iub_url}
      when={
        showDate ? (
          <>
            <time dateTime={item.deadline_at}>
              {date(item.deadline_date).slice(0, 6)}
            </time>
            <small>
              {item.days_left <= 1 ? <RowWarning>{left}</RowWarning> : left}
            </small>
          </>
        ) : (
          <time dateTime={item.deadline_at}>{item.deadline_time}</time>
        )
      }
      meta={
        <>
          {showBuyer && <TenderBuyer item={item} />}
          {item.cpv?.label && (
            <span title={cpvText(item.cpv)}>{item.cpv.label}</span>
          )}
          {item.lot_count ? (
            <span>
              {number(item.lot_count)} {plural(item.lot_count, "daļa", "daļas")}
            </span>
          ) : null}
          {item.deadline_changed_on && <RowWarning>Termiņš grozīts</RowWarning>}
          {reason && <span>{reason}</span>}
        </>
      }
      value={
        <RowValue note={value?.label} missing="Cena nav publicēta">
          {value?.text}
        </RowValue>
      }
      details={{ facts: tenderFacts(item), links: tenderLinks(item) }}
      rowProps={rowProps}
    />
  );
}

export function TenderBuyer({ item }: { item: OpenTender }) {
  return item.buyer.linked ? (
    <Link href={`/company/${item.buyer.registration_number}`}>
      {item.buyer.name}
    </Link>
  ) : (
    <span>{item.buyer.name}</span>
  );
}
