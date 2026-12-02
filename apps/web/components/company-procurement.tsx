"use client";

import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import { ArrowUpRight } from "lucide-react";
import { date, money, number, plural } from "@/lib/format";
import {
  countdown,
  cpvText,
  percent,
  tenderValue,
  type OpenTender,
  type ProcurementActivity,
  type ProcurementSource,
  type TenderBuyer,
  contractFigures,
  matchReason,
  type TenderMatches,
} from "@/lib/procurement";
import {
  awardAmount,
  eur,
  eurShort,
  yearBars,
  type AwardItem,
  type Awards,
  type AwardSummary,
  type CatalogueOrders,
  type CatalogueSide,
} from "@/lib/procurement-extras";
import {
  numeric,
  recentRecords,
  safeUrl,
  textValue,
  type Row,
} from "@/lib/supplemental";
import type { Profile } from "@/lib/types";
import {
  AboutData,
  Block,
  Chip,
  Fold,
  More,
  Stats,
  Status,
  TabTitle,
  tab,
  useFetched,
  useReveal,
} from "./company-tab-ui";
import styles from "./company-procurement.module.css";

type ContractsSection = Profile["sections"][number];

const years = (first?: number | null, last?: number | null) =>
  first && last ? (first === last ? `${first}` : `${first}–${last}`) : "";
const AWARDS_PAGE = 10;

function Buyer({ buyer }: { buyer: TenderBuyer }) {
  const name = buyer.name || "Pasūtītājs ārpus UR kopijas";
  return buyer.linked ? (
    <Link href={`/company/${buyer.registration_number}`}>{name}</Link>
  ) : (
    <span>{name}</span>
  );
}

function Ext({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noreferrer">
      {children}
      <ArrowUpRight size={11} aria-hidden="true" />
    </a>
  );
}

/* ───── Open tenders of the company as buyer ───── */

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
    value ? `${value.text}` : null,
  ].filter(Boolean);
  return (
    <li className={tab.row}>
      <div className={tab.main}>
        <p className={`${tab.title} ${styles.clamp}`}>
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

function OpenTenders({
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

type BuyerProfile = {
  available: boolean;
  years?: {
    year: number;
    contracts: number;
    amount: number;
    other_currency: number;
  }[];
  since?: number;
  suppliers?: {
    registration_number: string;
    name: string;
    contracts: number;
    amount: number;
    share: number | null;
  }[];
  supplier_count?: number;
  unnamed_suppliers?: { suppliers: number; contracts: number; amount: number };
  /** Multi-supplier contracts (frameworks): counted once, credited to no single supplier. */
  shared_contracts?: { contracts: number; amount: number; suppliers: number };
  recent_amount?: number;
  recent_contracts?: number;
  categories?: { code: string; label: string | null; awards: number }[];
  note?: string;
};

/** What the company buys as a contracting authority: contracts per year, main suppliers, main CPV classes. */
function BuyerOverview({ company }: { company: string }) {
  const { data } = useFetched<BuyerProfile>(
    `/api/v1/companies/${company}/buyer-profile`,
    "Pasūtītāja pārskatu neizdevās ielādēt.",
  );
  if (!data?.available || (data.recent_contracts ?? 0) < 5) return null;
  const years = data.years || [];
  const peak = Math.max(...years.map((y) => y.amount), 1);
  const unnamed = data.unnamed_suppliers;
  const shared = data.shared_contracts;
  return (
    <Block title="Pasūtītāja pārskats">
      <ul className={styles.years} aria-label="Noslēgtie līgumi pa gadiem">
        {years.map((y) => (
          <li key={y.year}>
            <span className={styles.yearLabel}>{y.year}</span>
            <span className={styles.bar} aria-hidden="true">
              <i
                style={{ width: `${Math.max(2, (y.amount / peak) * 100)}%` }}
              />
            </span>
            <span className={styles.yearValue}>
              {eurShort(y.amount)} · {number(y.contracts)}{" "}
              {plural(y.contracts, "līgums", "līgumi")}
            </span>
          </li>
        ))}
      </ul>
      {data.suppliers && data.suppliers.length > 0 && (
        <>
          <h4 className={styles.subhead}>
            Galvenie piegādātāji · {data.since}–{years.at(-1)?.year}
          </h4>
          <Ranked
            rows={data.suppliers.map((s) => ({
              key: s.registration_number,
              name: (
                <Link href={`/company/${s.registration_number}`}>{s.name}</Link>
              ),
              figure: `${eurShort(s.amount)}${s.share !== null ? ` · ${percent(s.share)}` : ""} · ${number(s.contracts)} ${plural(s.contracts, "līgums", "līgumi")}`,
            }))}
          />
          {unnamed && unnamed.suppliers > 0 && (
            <p className={styles.reason}>
              Vēl {number(unnamed.suppliers)} piegādātāji ārpus UR kopijas ·{" "}
              {eurShort(unnamed.amount)}
            </p>
          )}
          {shared && shared.contracts > 0 && (
            <p className={styles.reason}>
              {number(shared.contracts)}{" "}
              {plural(shared.contracts, "līgums", "līgumi")} ar vairākiem
              piegādātājiem · {eurShort(shared.amount)} (nav pieskaitīti
              nevienam piegādātājam)
            </p>
          )}
        </>
      )}
      {data.categories && data.categories.length > 0 && (
        <>
          <h4 className={styles.subhead}>Biežākās jomas (IUB, CPV klase)</h4>
          <ul className={styles.chips}>
            {data.categories.map((c) => (
              <li key={c.code}>
                {c.label || `CPV ${c.code}`} <span>{number(c.awards)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
      {data.note && (
        <details className={styles.how}>
          <summary>Kā aprēķināts</summary>
          <p>{data.note}</p>
        </details>
      )}
    </Block>
  );
}

/** Open tenders in the CPV classes the company has bid on or won before. */
function MatchedTenders({ company }: { company: string }) {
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

/* ───── EIS contract documents ───── */

/** One figure per contract: amendments replace, never add to, the original. */
const figures = (rows: Row[]) => contractFigures(rows);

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

function Contracts({
  section,
  company,
}: {
  section: ContractsSection;
  company: string;
}) {
  const rows = recentRecords(section.rows);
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
          <Contract key={index} row={row} company={company} />
        ))}
      </ul>
      <More left={rows.length - count} onClick={more} />
    </Block>
  );
}

/* ───── Bidding, competitors and offers received ───── */

type Bidding = NonNullable<ProcurementActivity["bidding"]>;

function Ranked({
  rows,
}: {
  rows: { key: string; name: ReactNode; figure: string }[];
}) {
  const { count, more } = useReveal(5, 10);
  return (
    <>
      <ul className={tab.list} data-dense>
        {rows.slice(0, count).map((row) => (
          <li className={tab.row} key={row.key}>
            <div className={tab.main}>
              <p className={tab.title}>{row.name}</p>
            </div>
            <div className={tab.end}>
              <span className={tab.muted}>{row.figure}</span>
            </div>
          </li>
        ))}
      </ul>
      <More left={rows.length - count} onClick={more} />
    </>
  );
}

function Participation({ bidding }: { bidding: Bidding }) {
  const { count, more } = useReveal(5, 10);
  return (
    <>
      {bidding.co_bidders.length > 0 && (
        <Block title="Biežākie konkurenti">
          <Ranked
            rows={bidding.co_bidders.map((row) => ({
              key: row.company.registration_number,
              name: (
                <Link href={`/company/${row.company.registration_number}`}>
                  {row.company.name}
                </Link>
              ),
              figure: `${number(row.shared_procurements)} ${plural(
                row.shared_procurements,
                "kopīgs iepirkums",
                "kopīgi iepirkumi",
              )}`,
            }))}
          />
        </Block>
      )}
      {bidding.buyers.length > 0 && (
        <Block title="Pasūtītāji, kuros piedalījies">
          <Ranked
            rows={bidding.buyers.map((row) => ({
              key: row.buyer.registration_number,
              name: <Buyer buyer={row.buyer} />,
              figure: `${number(row.procurements)} ${plural(
                row.procurements,
                "iepirkums",
                "iepirkumi",
              )} · uzvarēti ${number(row.won)}`,
            }))}
          />
        </Block>
      )}
      {bidding.recent.length > 0 && (
        <Block title="Pēdējās dalības">
          <ul className={tab.list}>
            {bidding.recent.slice(0, count).map((row) => (
              <li className={tab.row} key={row.procurement_id}>
                <div className={tab.main}>
                  <p className={`${tab.title} ${styles.clamp}`}>
                    <a href={row.eis_url} target="_blank" rel="noreferrer">
                      {row.title || row.reference || "EIS iepirkums"}
                    </a>
                  </p>
                  <p className={tab.sub}>
                    {row.buyer && <Buyer buyer={row.buyer} />}
                    {row.opened_on
                      ? ` · ${date(row.opened_on)}`
                      : row.year
                        ? ` · ${row.year}`
                        : ""}
                    {row.lots > 1
                      ? ` · ${number(row.lots)} ${plural(row.lots, "daļa", "daļas")}`
                      : ""}
                  </p>
                </div>
                <div className={tab.end}>
                  <Chip tone={row.won_lots > 0 ? "ok" : "quiet"}>
                    {row.won_lots > 0
                      ? row.lots > 1
                        ? `Līgums ${number(row.won_lots)} ${plural(row.won_lots, "daļai", "daļām")}`
                        : "Līgums noslēgts"
                      : "Līgums nav publicēts"}
                  </Chip>
                </div>
              </li>
            ))}
          </ul>
          <More left={bidding.recent.length - count} onClick={more} />
        </Block>
      )}
    </>
  );
}

function Offers({
  competition,
}: {
  competition: NonNullable<ProcurementActivity["competition"]>;
}) {
  return (
    <Block
      title="Piedāvājumi pasūtītāja iepirkumos"
      aside={years(competition.first_year, competition.last_year)}
    >
      <Stats
        items={[
          {
            label: "Vidēji piedāvājumi uz daļu",
            value:
              competition.average_offers != null
                ? number(competition.average_offers, 1)
                : "—",
          },
          {
            label: "Ar vienu piedāvājumu",
            value:
              competition.single_offer_share != null
                ? percent(competition.single_offer_share)
                : "—",
            hint: `${number(competition.single_offer)} no ${number(competition.with_offers)}`,
          },
          competition.no_offers > 0 && {
            label: "Daļas bez piedāvājumiem",
            value: number(competition.no_offers),
          },
        ]}
      />
    </Block>
  );
}

/* ───── IUB awards outside EIS ───── */

function AwardSummaryLine({
  label,
  summary,
}: {
  label: string;
  summary: AwardSummary;
}) {
  return (
    <span>
      {label} {number(summary.awards)}
      {summary.tender_awards > 0 && summary.tender_sum > 0 && (
        <>
          {" "}
          · {eurShort(summary.tender_sum)}
          {summary.framework_awards > 0 &&
            `, bez ${number(summary.framework_awards)} ietvara ${plural(summary.framework_awards, "līguma", "līgumiem")}`}
        </>
      )}
    </span>
  );
}

function Award({ item }: { item: AwardItem }) {
  const amount = awardAmount(item);
  const other = item.counterparty;
  const link = item.iub_url ?? item.eis_url;
  return (
    <li className={tab.row}>
      <div className={tab.main}>
        <p className={`${tab.title} ${styles.clamp}`}>
          {link ? (
            <a href={link} target="_blank" rel="noreferrer">
              {item.title}
            </a>
          ) : (
            item.title
          )}
        </p>
        <p className={tab.sub}>
          {item.role === "supplier" ? "Pasūtītājs" : "Uzvarētājs"}
          {": "}
          {other ? (
            other.linked ? (
              <Link href={`/company/${other.registration_number}`}>
                {other.name}
              </Link>
            ) : (
              (other.name ?? "ārpus UR kopijas")
            )
          ) : (
            "ārpus UR kopijas"
          )}
          {item.date ? ` · ${date(item.date)}` : ""}
          {item.lot ? ` · ${item.lot}. daļa` : ""}
          {item.contract_reference ? ` · ${item.contract_reference}` : ""}
        </p>
      </div>
      <div className={tab.end}>
        <span>{amount ? amount.text : "—"}</span>
        {amount && item.amount_kind === "framework_maximum" && (
          <small>ietvara maksimums</small>
        )}
      </div>
    </li>
  );
}

function IubAwards({
  awards,
  items,
  loading,
  onMore,
}: {
  awards: Awards;
  items: AwardItem[];
  loading: boolean;
  onMore: () => void;
}) {
  const supplier = awards.summary?.supplier;
  const buyer = awards.summary?.buyer;
  return (
    <Block title="Līgumi ārpus EIS · IUB">
      <p className={`${tab.sub} ${styles.lead}`}>
        {supplier && (
          <AwardSummaryLine label="Kā uzvarētājam" summary={supplier} />
        )}
        {buyer && <AwardSummaryLine label="Kā pasūtītājam" summary={buyer} />}
      </p>
      <ul className={tab.list}>
        {items.map((item) => (
          <Award key={item.id} item={item} />
        ))}
      </ul>
      <More
        left={awards.total - items.length}
        busy={loading}
        onClick={onMore}
      />
    </Block>
  );
}

/* ───── EIS e-catalogue ───── */

function CatalogueSideBlock({
  title,
  partyTitle,
  side,
}: {
  title: string;
  partyTitle: string;
  side: CatalogueSide;
}) {
  const { totals } = side;
  const { bars, unit } = yearBars(side.years);
  return (
    <Block title={title} aside={years(totals.first_year, totals.last_year)}>
      <Stats
        items={[
          {
            label: "Pasūtīts",
            value: eur(totals.order_sum),
            hint: `${number(totals.orders)} ${plural(totals.orders, "pasūtījums", "pasūtījumi")} · ${number(totals.order_lines)} ${plural(totals.order_lines, "pozīcija", "pozīcijas")} · ${number(totals.parties)} ${plural(totals.parties, "partneris", "partneri")}`,
          },
          totals.delivery_sum != null && {
            label: "Kvalificētas piegādes",
            value: eur(totals.delivery_sum),
          },
        ]}
      />
      {bars.length > 1 && (
        <ol
          className={styles.bars}
          aria-label={`Pasūtījumu summa pa gadiem, ${unit}`}
        >
          {bars.map((bar) => (
            <li
              key={bar.year}
              title={`${bar.year}: ${eur(bar.order_sum)} pasūtīts, ${eur(bar.delivery_sum)} piegādāts`}
            >
              <b>{bar.label}</b>
              <span className={styles.track}>
                <i style={{ height: `${bar.height}%` }} />
              </span>
              <small>{bar.year}</small>
            </li>
          ))}
        </ol>
      )}
      <div className={styles.cols}>
        {side.catalogues.length > 0 && (
          <div>
            <p className={styles.subhead}>Katalogi</p>
            <Ranked
              rows={side.catalogues.map((row) => ({
                key: row.code,
                name: (
                  <>
                    {row.label ?? row.code}
                    {row.label && (
                      <span className={tab.muted}> · {row.code}</span>
                    )}
                  </>
                ),
                figure: eurShort(row.order_sum),
              }))}
            />
          </div>
        )}
        {side.parties.length > 0 && (
          <div>
            <p className={styles.subhead}>{partyTitle}</p>
            <Ranked
              rows={side.parties.map((row) => ({
                key: row.company.registration_number,
                name: row.company.linked ? (
                  <Link href={`/company/${row.company.registration_number}`}>
                    {row.company.name}
                  </Link>
                ) : (
                  (row.company.name ?? "Ārpus UR kopijas")
                ),
                figure: eurShort(row.order_sum),
              }))}
            />
          </div>
        )}
      </div>
    </Block>
  );
}

/* ───── The tab ───── */

const sourceLine = (source: ProcurementSource) => (
  <li key={source.key}>
    <a href={source.dataset_url} target="_blank" rel="noreferrer">
      {source.title}
    </a>{" "}
    · {source.licence} · kopija {date(source.acquired_at)}
  </li>
);

/**
 * Iepirkumi: the numbers first (contracts, bids, wins, open tenders), then compact lists for
 * contracts, competitors and recent bids, IUB awards outside EIS and e-catalogue orders.
 * Every method note and source line sits in the one "Par datiem" at the bottom.
 */
export default function CompanyProcurement({
  company,
  contracts,
}: {
  company: string;
  contracts?: ContractsSection;
}) {
  const activity = useFetched<ProcurementActivity>(
    `/api/v1/companies/${company}/procurement-activity`,
    "Iepirkumu dalības datus neizdevās ielādēt.",
  );
  const catalogue = useFetched<CatalogueOrders>(
    `/api/v1/companies/${company}/catalogue-orders`,
    "E-kataloga datus neizdevās ielādēt.",
  );
  const first = useFetched<Awards>(
    `/api/v1/companies/${company}/procurement-awards?limit=${AWARDS_PAGE}&offset=0`,
    "IUB līgumu paziņojumus neizdevās ielādēt.",
  );
  const [more, setMore] = useState<AwardItem[]>([]);
  const [awardsBusy, setAwardsBusy] = useState(false);
  const [awardsError, setAwardsError] = useState("");
  useEffect(() => setMore([]), [company]);
  const awards = first.data;
  const awardItems = awards ? [...awards.items, ...more] : [];
  async function moreAwards() {
    setAwardsBusy(true);
    setAwardsError("");
    try {
      const response = await fetch(
        `/api/v1/companies/${company}/procurement-awards?limit=${AWARDS_PAGE}&offset=${awardItems.length}`,
      );
      if (!response.ok) throw new Error();
      const result = (await response.json()) as Awards;
      setMore((current) => [...current, ...result.items]);
    } catch {
      setAwardsError("IUB līgumu paziņojumus neizdevās ielādēt.");
    } finally {
      setAwardsBusy(false);
    }
  }

  const rows = contracts?.rows || [];
  const asSupplier = figures(rows.filter((row) => row.role !== "Pasūtītājs"));
  const asBuyer = figures(rows.filter((row) => row.role === "Pasūtītājs"));
  const split = asSupplier.count > 0 && asBuyer.count > 0;
  const contractStat = (
    label: string,
    f: ReturnType<typeof contractFigures>,
  ): { label: string; value: string; hint?: string } => ({
    label,
    value: number(f.count),
    hint:
      f.priced > 0
        ? `kopsumma ${eurShort(f.sum)}${f.priced < f.count ? ", daļai bez EUR summas" : ""}`
        : undefined,
  });

  const act = activity.data?.available ? activity.data : null;
  const open = act?.open_tenders;
  const bidding = act?.bidding;
  const competition = act?.competition;
  const awardsShown = awards?.available && awards.total > 0;
  const catalogueData = catalogue.data?.available ? catalogue.data : null;
  const hasAnything =
    rows.length > 0 ||
    Boolean(open?.total || bidding || competition || awardsShown) ||
    Boolean(catalogueData?.as_supplier || catalogueData?.as_buyer);
  const loading = !activity.data && !activity.error;

  const sources = new Map<string, ProcurementSource>();
  for (const source of [
    ...(act?.sources || []),
    ...(awards?.sources || []),
    ...(catalogueData?.sources || []),
  ])
    sources.set(source.key, source);
  const winRate =
    bidding && bidding.procurements > 0
      ? percent(bidding.won_procurements / bidding.procurements)
      : null;
  return (
    <section aria-labelledby="procurement-title" className={styles.tab}>
      <TabTitle id="procurement-title">Iepirkumi</TabTitle>
      <Stats
        items={[
          rows.length > 0 &&
            (split
              ? contractStat("Līgumi kā piegādātājam", asSupplier)
              : contractStat(
                  asBuyer.count ? "Līgumi kā pasūtītājam" : "Līgumi",
                  asBuyer.count ? asBuyer : asSupplier,
                )),
          split && contractStat("Līgumi kā pasūtītājam", asBuyer),
          bidding && {
            label: "Piedalījies iepirkumos",
            value: number(bidding.procurements),
            hint: years(bidding.first_year, bidding.last_year),
          },
          bidding && {
            label: "Uzvarējis",
            value: number(bidding.won_procurements),
            hint: winRate ? `uzvaru īpatsvars ${winRate}` : undefined,
          },
          open &&
            open.total > 0 && {
              label: "Atvērtie konkursi",
              value: number(open.total),
              hint: "kā pasūtītājam",
            },
        ]}
      />
      <Status
        loading={loading ? "Ielādējam iepirkumu datus…" : undefined}
        error={activity.error}
        onRetry={activity.retry}
      />
      <BuyerOverview company={company} />
      {open && open.total > 0 && (
        <OpenTenders tenders={open} company={company} />
      )}
      <MatchedTenders company={company} />
      {contracts && rows.length > 0 && (
        <Contracts section={contracts} company={company} />
      )}
      {bidding && <Participation bidding={bidding} />}
      {competition && <Offers competition={competition} />}
      {awards && awardsShown && (
        <IubAwards
          awards={awards}
          items={awardItems}
          loading={awardsBusy}
          onMore={moreAwards}
        />
      )}
      {awardsError && <Status error={awardsError} onRetry={moreAwards} />}
      {first.error && <Status error={first.error} onRetry={first.retry} />}
      {catalogueData?.as_supplier && (
        <CatalogueSideBlock
          title="E-katalogs · pārdošana"
          partyTitle="Pasūtītāji"
          side={catalogueData.as_supplier}
        />
      )}
      {catalogueData?.as_buyer && (
        <CatalogueSideBlock
          title="E-katalogs · pirkumi"
          partyTitle="Piegādātāji"
          side={catalogueData.as_buyer}
        />
      )}
      {catalogue.error && (
        <Status error={catalogue.error} onRetry={catalogue.retry} />
      )}
      {!loading && !hasAnything && !activity.error && (
        <p className={tab.empty}>Iepirkumu ierakstu nav.</p>
      )}
      <AboutData>
        {rows.length > 0 && (
          <p>
            Līguma dokumenta summa nav faktiskais maksājums. Vienam iepirkumam
            var būt vairāki līgumi vai grozījumi; kopsumma saskaita dokumentu
            summas.{" "}
            {contracts && safeUrl(contracts.source) && (
              <a
                href={safeUrl(contracts.source)!}
                target="_blank"
                rel="noreferrer"
              >
                Atvērt datu avotu
              </a>
            )}
          </p>
        )}
        {act?.notes?.tenders && open && open.total > 0 && (
          <p>{act.notes.tenders}</p>
        )}
        {act?.notes?.competition && competition && (
          <p>{act.notes.competition}</p>
        )}
        {act?.notes?.bidding && bidding && <p>{act.notes.bidding}</p>}
        {awardsShown && awards?.note && <p>{awards.note}</p>}
        {catalogueData?.note && <p>{catalogueData.note}</p>}
        {sources.size > 0 && <ul>{[...sources.values()].map(sourceLine)}</ul>}
      </AboutData>
    </section>
  );
}
