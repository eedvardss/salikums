import Link from "next/link";
import type { ReactNode } from "react";
import { ArrowUpRight, ChevronDown } from "lucide-react";
import { date, number, plural } from "@shared/lib/format";
import {
  countdown,
  cpvText,
  tenderValue,
  type OpenTender,
} from "@shared/lib/procurement";
import styles from "./ledger.module.css";

/** One open tender as a ledger row: deadline · title, buyer, area · published value. */
export default function TenderRow({
  item,
  showBuyer = true,
  showDate = false,
  reason,
}: {
  item: OpenTender;
  showBuyer?: boolean;
  /** Show the deadline date and countdown, for lists not grouped by day. */
  showDate?: boolean;
  /** Why this tender is listed (a company's matching CPV history). */
  reason?: ReactNode;
}) {
  const value = tenderValue(item.value);
  // Some buyers publish titles in lower case.
  const title =
    item.title.charAt(0).toLocaleUpperCase("lv") + item.title.slice(1);
  const link = item.eis_url || item.iub_url;
  const soon = item.days_left <= 1;
  const facts = [
    ["Procedūra", item.procedure],
    ["Regulējums", item.legal_framework],
    ["Priekšmets", item.subject_type],
    ["Izsludināts", item.published_on ? date(item.published_on) : null],
    [
      "Termiņš grozīts",
      item.deadline_changed_on ? date(item.deadline_changed_on) : null,
    ],
    ["Iepirkuma numurs", item.reference],
    ["CPV", item.cpv ? cpvText(item.cpv) : null],
    [
      "Papildu CPV",
      item.cpv_additional.length
        ? item.cpv_additional.map(cpvText).join("; ")
        : null,
    ],
  ].filter(([, v]) => v);
  return (
    <li className={styles.row}>
      <div className={styles.when}>
        <time dateTime={item.deadline_at}>
          {showDate ? date(item.deadline_date).slice(0, 6) : item.deadline_time}
        </time>
        {showDate ? (
          <small className={soon ? styles.soon : undefined}>
            {countdown(item.days_left)}
          </small>
        ) : null}
      </div>
      <div className={styles.what}>
        {link ? (
          <a
            className={styles.title}
            href={link}
            target="_blank"
            rel="noreferrer"
          >
            {title}
            <ArrowUpRight size={13} aria-label="(atveras EIS vai IUB)" />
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
          {item.cpv?.label && (
            <span className={styles.area} title={cpvText(item.cpv)}>
              {item.cpv.label}
            </span>
          )}
          {item.procedure && (
            <span className={styles.quiet}>{item.procedure}</span>
          )}
          {item.lot_count ? (
            <span className={styles.quiet}>
              {number(item.lot_count)} {plural(item.lot_count, "daļa", "daļas")}
            </span>
          ) : null}
          {item.deadline_changed_on && (
            <span className={styles.soon}>Termiņš grozīts</span>
          )}
        </div>
        {reason && <div className={styles.reason}>{reason}</div>}
        <details className={styles.details}>
          <summary>
            Detaļas <ChevronDown size={12} aria-hidden="true" />
          </summary>
          <dl>
            {facts.map(([label, v]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{v}</dd>
              </div>
            ))}
          </dl>
          <div className={styles.actions}>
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
      </div>
      <div className={`${styles.value} ${value ? "" : styles.none}`}>
        {value ? (
          <>
            {value.text}
            <small>{value.label}</small>
          </>
        ) : (
          "Līgumcena nav publicēta"
        )}
      </div>
    </li>
  );
}
