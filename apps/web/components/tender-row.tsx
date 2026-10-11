import Link from "next/link";
import type { ReactNode } from "react";
import { ArrowUpRight } from "lucide-react";
import { date, number, plural } from "@/lib/format";
import {
  countdown,
  cpvText,
  tenderValue,
  type OpenTender,
} from "@/lib/procurement";
import styles from "./open-tenders.module.css";

/** One open tender: title, buyer, CPV, published value and Riga deadline. */
export default function TenderRow({
  item,
  showBuyer = true,
  reason,
}: {
  item: OpenTender;
  showBuyer?: boolean;
  /** Why this tender is listed (a company's matching CPV history). */
  reason?: ReactNode;
}) {
  const value = tenderValue(item.value);
  // Some buyers publish titles in lower case.
  const title =
    item.title.charAt(0).toLocaleUpperCase("lv") + item.title.slice(1);
  const link = item.eis_url || item.iub_url;
  const facts = [
    ["Procedūra", item.procedure],
    ["Regulējums", item.legal_framework],
    ["Priekšmets", item.subject_type],
    ["Izsludināts", item.published_on ? date(item.published_on) : null],
    [
      "Termiņš grozīts",
      item.deadline_changed_on ? date(item.deadline_changed_on) : null,
    ],
    ["Daļas", item.lot_count ? number(item.lot_count) : null],
    ["Iepirkuma numurs", item.reference],
    [
      "Papildu CPV",
      item.cpv_additional.length
        ? item.cpv_additional.map(cpvText).join("; ")
        : null,
    ],
  ].filter(([, v]) => v);
  return (
    <li className={styles.row}>
      <div className={styles.main}>
        {link ? (
          <a
            className={styles.title}
            href={link}
            target="_blank"
            rel="noreferrer"
          >
            {title}
          </a>
        ) : (
          <span className={styles.title}>{title}</span>
        )}
        <div className={styles.meta}>
          {showBuyer &&
            (item.buyer.linked ? (
              <Link href={`/company/${item.buyer.registration_number}`}>
                {item.buyer.name}
              </Link>
            ) : (
              <span>{item.buyer.name}</span>
            ))}
          {item.procedure && <span>{item.procedure}</span>}
          {item.lot_count ? (
            <span>
              {number(item.lot_count)} {plural(item.lot_count, "daļa", "daļas")}
            </span>
          ) : null}
        </div>
        {item.cpv && <div className={styles.cpv}>{cpvText(item.cpv)}</div>}
        {reason && <div className={styles.reason}>{reason}</div>}
      </div>
      <div className={styles.value}>
        <strong>{value ? value.text : "Nav publicēta"}</strong>
        <span>{value ? value.label : "Paredzamā līgumcena"}</span>
      </div>
      <div className={styles.deadline}>
        <strong>
          <time dateTime={item.deadline_at}>
            {date(item.deadline_date)} {item.deadline_time}
          </time>
        </strong>
        <span
          className={styles.countdown}
          data-soon={item.days_left <= 3 || undefined}
        >
          {countdown(item.days_left)}
        </span>
        {item.deadline_changed_on && <span>Termiņš grozīts</span>}
      </div>
      <details className={styles.details}>
        <summary>Detaļas</summary>
        <dl>
          {facts.map(([label, v]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
        <div className={styles.links}>
          {item.eis_url && (
            <a href={item.eis_url} target="_blank" rel="noreferrer">
              EIS iepirkums <ArrowUpRight size={12} aria-hidden="true" />
            </a>
          )}
          {item.iub_url && (
            <a href={item.iub_url} target="_blank" rel="noreferrer">
              IUB paziņojums <ArrowUpRight size={12} aria-hidden="true" />
            </a>
          )}
        </div>
      </details>
    </li>
  );
}
