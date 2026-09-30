"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowUpRight, Info } from "lucide-react";
import type { Profile } from "@/lib/types";
import { date, money, number } from "@/lib/format";
import {
  groupedSources,
  numeric,
  quarterlyTaxes,
  recentRecords,
  safeUrl,
  textValue,
  visibleFields,
  type Row,
} from "@/lib/supplemental";
import Select from "./select";
import ScrollResults from "./scroll-results";
import styles from "./compact-contracts.module.css";

type Section = Profile["sections"][number];
function External({
  href,
  children,
}: {
  href: unknown;
  children: React.ReactNode;
}) {
  const url = safeUrl(href);
  return url ? (
    <a className="source-link" href={url} target="_blank" rel="noreferrer">
      {children}
      <ArrowUpRight size={13} />
    </a>
  ) : (
    <>{children}</>
  );
}
export function Taxes({
  taxes,
  rating,
  quarterly,
}: {
  taxes: Profile["taxes"];
  rating: Profile["rating"];
  quarterly?: Section;
}) {
  const [period, setPeriod] = useState(taxes.length ? "annual" : "quarterly");
  const [shown, setShown] = useState(10);
  useEffect(() => setShown(10), [period, taxes, quarterly?.rows]);
  const quarters = quarterlyTaxes(quarterly?.rows || []);
  const annual = [...taxes]
    .sort((a, b) => b.year - a.year)
    .map((t) => ({
      ...t,
      period: String(t.year),
      vat_paid: null,
      vat_refunded: null,
    }));
  const rows = period === "annual" ? annual : quarters;
  const hasVat =
    period === "quarterly" &&
    rows.some((r) => r.vat_paid !== null || r.vat_refunded !== null);
  return (
    <div className="tax-content">
      <div className="tax-toolbar">
        {rating && (
          <div className="tax-rating-compact">
            <span
              className={`tax-grade ${rating.value === "A" ? "tax-grade-good" : ""}`}
              aria-label={`VID reitings ${rating.value}`}
            >
              {rating.value}
            </span>
            <div>
              <strong>{rating.description || "VID reitings"}</strong>
              <span>VID reitings · {date(rating.date)}</span>
            </div>
          </div>
        )}
        {annual.length > 0 && quarters.length > 0 && (
          <Select
            label="Nodokļu periods"
            value={period}
            onValueChange={(v) => {
              setPeriod(v);
              setShown(10);
            }}
            options={[
              { value: "annual", label: "Pa gadiem" },
              { value: "quarterly", label: "Pa ceturkšņiem" },
            ]}
          />
        )}
      </div>
      {rows.length ? (
        <ScrollResults
          label="Nodokļu maksājumi"
          hasMore={shown < rows.length}
          onLoadMore={() =>
            setShown((count) => Math.min(count + 10, rows.length))
          }
          resetKey={period}
        >
          <table className="annual-table tax-table">
            <thead>
              <tr>
                <th scope="col">
                  {period === "annual" ? "Gads" : "Ceturksnis"}
                </th>
                <th scope="col">Nodokļi kopā</th>
                <th scope="col">
                  <abbr title="Iedzīvotāju ienākuma nodoklis">IIN</abbr>
                </th>
                <th scope="col">
                  <abbr title="Valsts sociālās apdrošināšanas obligātās iemaksas">
                    VSAOI
                  </abbr>
                </th>
                {hasVat && (
                  <>
                    <th scope="col">PVN iemaksa</th>
                    <th scope="col">PVN atmaksa</th>
                  </>
                )}
                <th scope="col">Vid. darbinieki</th>
              </tr>
            </thead>
            <tbody>
              {rows.slice(0, shown).map((r, i) => (
                <tr key={`${r.period}-${i}`}>
                  <th scope="row">{r.period}</th>
                  {[
                    r.total_paid,
                    r.personal_income_tax,
                    r.social_insurance,
                    ...(hasVat ? [r.vat_paid, r.vat_refunded] : []),
                  ].map((n, j) => (
                    <td
                      key={j}
                      className={n !== null && n < 0 ? "negative" : ""}
                    >
                      {money(n)}
                    </td>
                  ))}
                  <td>{number(r.employees, 2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollResults>
      ) : (
        <p className="empty-inline">Nodokļu maksājumu dati nav pieejami.</p>
      )}
      <details className="statement-info">
        <summary>
          <Info size={13} /> Par nodokļu datiem
        </summary>
        <p>
          Avots: VID. Darbinieki — vidējais nodarbināto skaits periodā; tas var
          atšķirties no gada pārskata. Summas pārrēķinātas no tūkstošiem EUR. —
          nav datu; 0 — publicēta nulle.
        </p>
      </details>
    </div>
  );
}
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
  const facts = [
    ["Noslēgts", date(textValue(row.Liguma_dok_noslegsanas_datums))],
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
  ].filter(([, value]) => value && value !== "—");
  const summaryFacts = facts.filter(([label]) =>
    ["Noslēgts", "Izpilde līdz", "Iepirkuma numurs"].includes(label || ""),
  );
  const extraFacts = facts.filter(
    ([label]) =>
      !["Noslēgts", "Izpilde līdz", "Iepirkuma numurs"].includes(label || ""),
  );
  return (
    <article className={`contract-record ${styles.record}`}>
      <div className="contract-heading">
        <div>
          <h3>{textValue(row.Iepirkuma_nosaukums) || "Iepirkuma līgums"}</h3>
          {counterparty && (
            <p>
              {isBuyer ? "Piegādātājs" : "Pasūtītājs"}:{" "}
              {counterpartyId &&
              /^\d{11}$/.test(counterpartyId) &&
              counterpartyId !== company ? (
                <Link href={`/company/${counterpartyId}`}>{counterparty}</Link>
              ) : (
                counterparty
              )}
            </p>
          )}
        </div>
        <div className="contract-amount">
          <strong>{money(amount, currency)}</strong>
          <span>{current !== null ? "Līguma summa" : "Sākotnējā summa"}</span>
        </div>
      </div>
      <div className={styles.metadata}>
        <dl className={styles.facts}>
          {summaryFacts.map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
        <div className={`contract-links ${styles.links}`}>
          {safeUrl(row.Hipersaite_uz_IUB_publikaciju) && (
            <External href={row.Hipersaite_uz_IUB_publikaciju}>
              IUB publikācija
            </External>
          )}
          {safeUrl(row.Hipersaite_EIS_kura_pieejams_zinojums) && (
            <External href={row.Hipersaite_EIS_kura_pieejams_zinojums}>
              EIS iepirkums
            </External>
          )}
        </div>
      </div>
      {extraFacts.length > 0 && (
        <details className={styles.details}>
          <summary>Līguma detaļas</summary>
          <dl className={styles.extraFacts}>
            {extraFacts.map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        </details>
      )}
    </article>
  );
}
export function SupplementalSection({
  section,
  company,
}: {
  section: Section;
  company: string;
}) {
  const [shown, setShown] = useState(10);
  useEffect(() => setShown(10), [company, section.id, section.rows]);
  const contracts = section.id === "eis_contracts";
  const rows = recentRecords(section.rows);
  if (contracts)
    return (
      <>
        <ScrollResults
          label="Uzņēmuma iepirkumu līgumi"
          hasMore={shown < rows.length}
          onLoadMore={() => setShown((value) => value + 10)}
          resetKey={`${company}:${section.id}`}
        >
          <div className={styles.list}>
            {rows.slice(0, shown).map((row, index) => (
              <Contract key={index} row={row} company={company} />
            ))}
          </div>
        </ScrollResults>
        <details className="statement-info">
          <summary>
            <Info size={13} /> Par datiem
          </summary>
          <p>
            Līguma dokumenta summa nav faktiskais maksājums. Vienam iepirkumam
            var būt vairāki līgumi vai grozījumi.
          </p>
          <External href={section.source}>Atvērt datu avotu</External>
        </details>
      </>
    );
  return (
    <>
      <ScrollResults
        label={section.title}
        hasMore={shown < rows.length}
        onLoadMore={() =>
          setShown((count) => Math.min(count + 10, rows.length))
        }
        resetKey={`${company}:${section.id}`}
      >
        <div className="supplemental-records">
          {rows.slice(0, shown).map((row, i) => {
            const fields = visibleFields(section.id, row);
            return (
              <div className="supplemental-record" key={i}>
                {fields.length ? (
                  <dl className="compact-record-facts">
                    {fields.map(({ key, label, value, format }) => (
                      <div key={key}>
                        <dt>{label}</dt>
                        <dd>
                          {format === "date"
                            ? date(value)
                            : format === "eur"
                              ? money(numeric(value))
                              : format === "money"
                                ? money(
                                    numeric(value),
                                    textValue(row.currency) || "",
                                  )
                                : format === "number"
                                  ? number(numeric(value), 2)
                                  : value}
                        </dd>
                      </div>
                    ))}
                  </dl>
                ) : (
                  <p className="empty-inline">
                    Detalizēta informācija par šo ierakstu pieejama avotā.
                  </p>
                )}
              </div>
            );
          })}
        </div>
      </ScrollResults>
      <details className="statement-info">
        <summary>
          <Info size={13} /> Par datiem
        </summary>
        {section.id === "eu_projects" && (
          <p>Finansējuma un līgumu summas nav faktiskie maksājumi.</p>
        )}
        <External href={section.source}>Atvērt datu avotu</External>
      </details>
    </>
  );
}
export function DataSources({
  sources,
  snapshot,
}: {
  sources: Profile["sources"];
  snapshot: string;
}) {
  const rows = groupedSources(sources);
  return (
    <div className="provenance">
      <div className="snapshot-line">
        <span>Datu kopija</span>
        <strong>{date(snapshot)}</strong>
      </div>
      <p className="source-intro">
        Kopijas datums nenorāda, kad mainījies katrs ieraksts. Aktuālo
        informāciju pārbaudi pirmavotā.
      </p>
      <ul className="sources-list compact-sources">
        {rows.map((s) => (
          <li key={`${s.name}:${s.url}`}>
            <External href={s.url}>{s.name}</External>
            <span>
              {date(s.first)}
              {date(s.first) !== date(s.last) ? ` – ${date(s.last)}` : ""}
            </span>
          </li>
        ))}
      </ul>
      <details className="statement-info">
        <summary>
          <Info size={13} /> Par datu interpretāciju
        </summary>
        <p>
          — nozīmē, ka avotā nav datu; 0 ir publicēta nulle. Individuālie un
          konsolidētie pārskati netiek summēti. LVL pārskati netiek pārrēķināti
          EUR.
        </p>
        <p>
          VID darbinieku vidējais skaits un UR gada pārskata darbinieki ir
          atšķirīgi rādītāji. Saistība ar uzņēmumu pati par sevi nenorāda uz
          risku; ieraksta neesamība nav apliecinājums riska neesamībai.
        </p>
      </details>
    </div>
  );
}
