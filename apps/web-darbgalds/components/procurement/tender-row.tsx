import type { ReactNode } from "react";
import Link from "next/link";
import { date, number, plural } from "@shared/lib/format";
import {
  countdown,
  cpvText,
  tenderValue,
  type OpenTender,
} from "@shared/lib/procurement";
import type { Fact } from "../facts";
import { LedgerRow, RowValue, RowWarning } from "../ledger/ledger";

/** Some buyers publish titles in lower case. */
export const tenderTitle = (item: OpenTender) =>
  item.title.charAt(0).toLocaleUpperCase("lv") + item.title.slice(1);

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

/** The published fields of the procedure. */
export function tenderFacts(item: OpenTender): Fact[] {
  return [
    ["Procedūra", item.procedure],
    ["Regulējums", item.legal_framework],
    ["Priekšmets", item.subject_type],
    ["Izsludināts", item.published_on && date(item.published_on)],
    [
      "Termiņš grozīts",
      item.deadline_changed_on && date(item.deadline_changed_on),
    ],
    ["Iepirkuma numurs", item.reference],
    ["CPV", item.cpv && cpvText(item.cpv)],
    ["Papildu CPV", item.cpv_additional.map(cpvText).join("; ")],
  ];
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
