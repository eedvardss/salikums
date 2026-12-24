import Link from "next/link";
import { date, number, plural } from "../../lib/format";
import {
  countdown,
  cpvText,
  matchReason,
  tenderValue,
  type OpenTender,
  type ProcurementActivity,
  type TenderMatches,
} from "../../lib/procurement";
import { Block, Chip, Fold, More, tab } from "../company-tab-ui";
import { useFetched } from "../use-fetched";
import { useReveal } from "../use-reveal";
import { Ext } from "./links";
import styles from "@design/company-procurement.module.css";

/** One open tender: title, procedure line, optional match reason, details and deadline. */
function Tender({ item, reason }: { item: OpenTender; reason?: string }) {
  const value = tenderValue(item.value);
  const title =
    item.title.charAt(0).toLocaleUpperCase("lv") + item.title.slice(1);
  const link = item.eis_url || item.iub_url;
  const meta = [
    item.procedure,
    item.lot_count
      ? `${number(item.lot_count)} ${plural(item.lot_count, "daļa", "daļas")}`
      : null,
    value?.text ?? null,
  ].filter(Boolean);
  return (
    <li className={tab.row}>
      <div className={tab.main}>
        <p className={`${tab.name} ${styles.clamp}`}>
          {link ? (
            <a href={link} target="_blank" rel="noreferrer">
              {title}
            </a>
          ) : (
            title
          )}
        </p>
        {(meta.length > 0 || item.cpv) && (
          <p className={tab.sub}>
            {[...meta, item.cpv && cpvText(item.cpv)].join(" · ")}
          </p>
        )}
        {reason && <p className={styles.reason}>{reason}</p>}
        <Fold
          label="Detaļas"
          facts={[
            ["Regulējums", item.legal_framework],
            ["Priekšmets", item.subject_type],
            ["Izsludināts", item.published_on ? date(item.published_on) : null],
            [
              "Termiņš grozīts",
              item.deadline_changed_on ? date(item.deadline_changed_on) : null,
            ],
            ["Iepirkuma numurs", item.reference],
            [
              "Papildu CPV",
              item.cpv_additional.length
                ? item.cpv_additional.map(cpvText).join("; ")
                : null,
            ],
            ["Paredzamā līgumcena", value ? value.label : "nav publicēta"],
          ]}
          links={
            <>
              {item.eis_url && <Ext href={item.eis_url}>EIS iepirkums</Ext>}
              {item.iub_url && <Ext href={item.iub_url}>IUB paziņojums</Ext>}
            </>
          }
        />
      </div>
      <div className={tab.end}>
        <time dateTime={item.deadline_at}>
          {date(item.deadline_date).slice(0, 6)} {item.deadline_time}
        </time>
        <small>
          <Chip tone={item.days_left <= 3 ? "warn" : "ok"}>
            {countdown(item.days_left)}
          </Chip>
        </small>
      </div>
    </li>
  );
}

/** Open tenders of the company as buyer. */
export function OpenTenders({
  tenders,
  company,
}: {
  tenders: NonNullable<ProcurementActivity["open_tenders"]>;
  company: string;
}) {
  const { count, more } = useReveal(5, 10);
  return (
    <Block title="Atvērtie konkursi">
      <ul className={tab.list}>
        {tenders.items.slice(0, count).map((item) => (
          <Tender key={item.id} item={item} />
        ))}
      </ul>
      <More left={tenders.items.length - count} onClick={more} />
      {tenders.total > tenders.items.length &&
        tenders.items.length <= count && (
          <Link
            className={tab.more}
            href={`/procurement/tenders?buyer=${company}`}
          >
            Visi konkursi →
          </Link>
        )}
    </Block>
  );
}

/** Open tenders in the CPV classes the company has bid on or won before. */
export function MatchedTenders({ company }: { company: string }) {
  const { data } = useFetched<TenderMatches>(
    `/api/v1/companies/${company}/tender-matches?limit=5`,
    "Atbilstošos konkursus neizdevās ielādēt.",
  );
  if (!data?.available || !data.items.length) return null;
  return (
    <Block title="Konkursi, kas atbilst pieredzei">
      <ul className={tab.list}>
        {data.items.slice(0, 3).map((item) => (
          <Tender key={item.id} item={item} reason={matchReason(item.match)} />
        ))}
      </ul>
      <Link className={tab.more} href={`/procurement/tenders?for=${company}`}>
        {data.total > 3
          ? `Visi ${number(data.total)} atbilstošie konkursi →`
          : "Atvērt konkursu sarakstā →"}
      </Link>
    </Block>
  );
}
