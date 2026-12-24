"use client";

import { useState } from "react";
import { ArrowUpRight, Info } from "lucide-react";
import type { Profile } from "@shared/lib/types";
import { date, money, number } from "@shared/lib/format";
import {
  groupedSources,
  quarterlyTaxes,
  safeUrl,
} from "@shared/lib/supplemental";
import Select from "@shared/components/select";
import ScrollResults from "./scroll-results";
import { useShownRows } from "@shared/components/use-shown-rows";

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
const withheldNote =
  "IIN un VSAOI nav rādīti, ja vidējais darbinieku skaits ir mazāks par algas aplēses minimumu vai nav zināms: tie atklātu atsevišķu cilvēku algu.";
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
  const { shown, hasMore, loadMore } = useShownRows<(typeof rows)[number]>(
    rows,
    [period, taxes, quarterly?.rows],
  );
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
            onValueChange={setPeriod}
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
          hasMore={hasMore}
          onLoadMore={loadMore}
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
              {shown.map((r, i) => (
                <tr key={`${r.period}-${i}`}>
                  <th scope="row">{r.period}</th>
                  {[
                    r.total_paid,
                    r.personal_income_tax,
                    r.social_insurance,
                    ...(hasVat ? [r.vat_paid, r.vat_refunded] : []),
                  ].map((n, j) =>
                    r.pay_taxes_withheld && (j === 1 || j === 2) ? (
                      <td key={j} className="withheld" title={withheldNote}>
                        paslēpts
                      </td>
                    ) : (
                      <td
                        key={j}
                        className={n !== null && n < 0 ? "negative" : ""}
                      >
                        {money(n)}
                      </td>
                    ),
                  )}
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
          nav datu; 0 — publicēta nulle; „paslēpts” — {withheldNote}
        </p>
      </details>
    </div>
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
