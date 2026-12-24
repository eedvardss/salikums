import Link from "next/link";
import { date, money } from "@shared/lib/format";
import {
  numeric,
  recentRecords,
  safeUrl,
  textValue,
  type Row,
} from "@shared/lib/supplemental";
import type { Profile } from "@shared/lib/types";
import { contractRowKeys } from "@shared/lib/company-procurement";
import { Block, Fold, More, tab, useReveal } from "../company-tab-ui";
import { Ext } from "@shared/components/company-procurement/links";
import styles from "../company-procurement.module.css";

export type ContractsSection = Profile["sections"][number];

/** One EIS contract document, seen from the company's side (buyer or supplier). */
function Contract({ row, company }: { row: Row; company: string }) {
  const isBuyer = row.role === "Pasūtītājs";
  const counterparty = textValue(
    row[isBuyer ? "Uzvaretaja_nosaukums" : "Pasutitaja_nosaukums"],
  );
  const counterpartyId = textValue(
    row[
      isBuyer
        ? "Uzvaretaja_registracijas_numurs"
        : "Pasutitaja_registracijas_numurs"
    ],
  );
  const current = numeric(row.Aktuala_liguma_summa);
  const amount = current ?? numeric(row.Sakotneja_liguma_summa);
  const currency =
    textValue(
      row[
        current !== null
          ? "Aktuala_liguma_summas_valuta"
          : "Sakotneja_liguma_summas_valuta"
      ],
    ) || "";
  const signed = date(textValue(row.Liguma_dok_noslegsanas_datums));
  const eis = safeUrl(row.Hipersaite_EIS_kura_pieejams_zinojums);
  const iub = safeUrl(row.Hipersaite_uz_IUB_publikaciju);
  const facts: [string, string | null][] = [
    ["Izpilde līdz", date(textValue(row.Liguma_izpilde_lidz))],
    ["Izbeigts", date(textValue(row.Izbeigsanas_datums))],
    ["Izbeigšanas iemesls", textValue(row.Izbeigsanas_iemesls)],
    ["Iepirkuma numurs", textValue(row.Iepirkuma_identifikacijas_numurs)],
    [
      "Līguma veids",
      row.Liguma_dok_veids === "Līgums"
        ? null
        : textValue(row.Liguma_dok_veids),
    ],
    ["Iepirkuma daļa", textValue(row.Iepirkuma_dalas_nosaukums)],
    ["Summa", current !== null ? "līguma summa" : "sākotnējā summa"],
  ];
  const title = textValue(row.Iepirkuma_nosaukums) || "Iepirkuma līgums";
  return (
    <li className={tab.row}>
      <div className={tab.main}>
        <p className={`${tab.title} ${styles.clamp}`}>
          {eis ? (
            <a href={eis} target="_blank" rel="noreferrer">
              {title}
            </a>
          ) : (
            title
          )}
        </p>
        <div className={`${tab.sub} ${tab.subline}`}>
          <span>
            {counterparty && (
              <>
                {isBuyer ? "Piegādātājs" : "Pasūtītājs"}:{" "}
                {counterpartyId &&
                /^\d{11}$/.test(counterpartyId) &&
                counterpartyId !== company ? (
                  <Link href={`/company/${counterpartyId}`}>
                    {counterparty}
                  </Link>
                ) : (
                  counterparty
                )}
              </>
            )}
            {signed !== "—" && (
              <>
                {counterparty ? " · " : ""}
                {signed}
              </>
            )}
          </span>
          <Fold
            inline
            facts={facts.map(([label, value]) => [
              label,
              value && value !== "—" ? value : null,
            ])}
            links={
              <>
                {iub && <Ext href={iub}>IUB publikācija</Ext>}
                {eis && <Ext href={eis}>EIS iepirkums</Ext>}
              </>
            }
          />
        </div>
      </div>
      <div className={tab.end}>
        <span>{money(amount, currency)}</span>
        {current === null && amount !== null && <small>sākotnējā</small>}
      </div>
    </li>
  );
}

/** The company's EIS contract documents, newest first, eight at a time. */
export function Contracts({
  section,
  company,
}: {
  section: ContractsSection;
  company: string;
}) {
  const rows = recentRecords(section.rows);
  const keys = contractRowKeys(rows);
  const { count, more } = useReveal(8, 20);
  return (
    <Block
      title="Līgumi"
      aside={
        <Link href={`/procurement?company=${company}`}>
          Meklēt iepirkumos →
        </Link>
      }
    >
      <ul className={tab.list}>
        {rows.slice(0, count).map((row, index) => (
          <Contract key={keys[index]} row={row} company={company} />
        ))}
      </ul>
      <More left={rows.length - count} onClick={more} />
    </Block>
  );
}
