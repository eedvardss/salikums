"use client";
import { useCallback, useEffect, useState } from "react";
import { createPortal, flushSync } from "react-dom";
import { Printer } from "lucide-react";
import type { Financial, Profile } from "@/lib/types";
import {
  date,
  money,
  number,
  plural,
  reportLabel,
  statusLabel,
} from "@/lib/format";
import {
  financialHighlights,
  periodLabel,
  previousComparable,
} from "@/lib/financial-highlights";
import {
  altmanZ,
  ratioText,
  scoreText,
  zoneLabels,
  type CapitalRow,
} from "@/lib/risk-indicator";
import { companySignals } from "@/lib/signals";
import { loadCompanySanctions } from "@/lib/company-sanctions-load";
import {
  checkedLists,
  confirmed,
  hiddenNote,
  listCounts,
  matchLabel,
  type CompanySanctions,
} from "@/lib/sanctions";
import {
  factCount,
  factLine,
  factSourceCaption,
  familyTitles,
  registerHighlights,
  type FactFamily,
} from "@/lib/register-facts";
import {
  barGeometry,
  contractsText,
  procurementTotals,
} from "@/lib/print-report";
import { groupedSources } from "@/lib/supplemental";
import { companyInsightName } from "@/lib/financial-insights";
import { roleDate, roleDetails, roleLabel } from "./people";
import "./print-report.css";

const MAX_YEARS = 8;
const MAX_PEOPLE = 40;
const MAX_MATCHES = 8;
/** undefined: still loading; null: could not be loaded. */
type Sanctions = CompanySanctions | null | undefined;

const metrics = [
  ["turnover", "Apgrozījums"],
  ["profit_after_tax", "Peļņa pēc nodokļiem"],
  ["assets", "Aktīvi"],
  ["employees", "Darbinieki"],
] as const;

/** A fixed-size bar chart: it must render while its page is not displayed. */
function Bars({
  reports,
  metric,
  label,
  selected,
}: {
  reports: Financial[];
  metric: (typeof metrics)[number][0];
  label: string;
  selected: Financial;
}) {
  const points = [...reports].reverse().slice(-MAX_YEARS);
  const values = points.map((r) => r[metric]);
  if (!values.some((v) => v != null)) return null;
  const width = 200,
    height = 44,
    { zero, bars } = barGeometry(values, width, height);
  const last = [...points].reverse().find((r) => r[metric] != null)!;
  return (
    <figure className="pr-chart">
      <figcaption>
        <span>{label}</span>
        <strong>
          {metric === "employees"
            ? number(last[metric])
            : money(last[metric], last.currency)}
        </strong>
      </figcaption>
      <svg
        viewBox={`0 0 ${width} ${height + 2}`}
        role="img"
        aria-label={`${label} pa gadiem`}
      >
        {bars.map((bar, index) =>
          bar ? (
            <rect
              key={points[index].id}
              x={bar.x}
              y={bar.y + 1}
              width={bar.width}
              height={bar.height}
              className={
                bar.negative
                  ? "pr-bar pr-negative"
                  : points[index].id === selected.id
                    ? "pr-bar pr-selected"
                    : "pr-bar"
              }
            />
          ) : null,
        )}
        <line
          x1="0"
          x2={width}
          y1={zero + 1}
          y2={zero + 1}
          className="pr-zero"
        />
      </svg>
      <div className="pr-years">
        <span>{points[0].year}</span>
        <span>{points.at(-1)!.year}</span>
      </div>
    </figure>
  );
}

function PrintReport({
  data,
  facts,
  series,
  selected,
  loaded,
}: {
  data: Profile;
  facts: [string, string | null | undefined][];
  series: Financial[];
  selected?: Financial;
  loaded: Sanctions;
}) {
  const { company, people, taxes, rating, coverage } = data;
  const id = company.registration_number;
  const capital = data.sections.find((s) => s.id === "equity_capitals")
    ?.rows as CapitalRow[] | undefined;
  const { highlights, unavailable } = selected
    ? financialHighlights(selected, series)
    : { highlights: [], unavailable: [] };
  const flags = registerHighlights(data.register_facts);
  const altman = altmanZ(selected, data.financials, company.industry, capital);
  const sanctions = loaded?.available ? loaded : null;
  const signals = companySignals(
    data,
    selected,
    sanctions
      ? { counts: sanctions.counts, lists: checkedLists(sanctions.checked) }
      : null,
  );
  const rows = series.slice(0, MAX_YEARS);
  const previous = selected ? previousComparable(selected, series) : undefined;
  const facts_ = data.register_facts;
  const contracts = procurementTotals(
    data.sections.find((s) => s.id === "eis_contracts")?.rows || [],
  );
  const activity = data.procurement_activity;
  const tax = taxes[0];
  const sourceGroups = [
    ...groupedSources(data.sources).reduce((groups, s) => {
      const range = `${date(s.first)}${date(s.first) !== date(s.last) ? `–${date(s.last)}` : ""}`;
      const key = `${new URL(s.url).hostname} · ${range}`;
      groups.set(key, [...(groups.get(key) || []), s.name]);
      return groups;
    }, new Map<string, string[]>()),
  ].map(([where, names]) => ({ key: where, where, names }));
  const url = `${window.location.origin}/company/${id}`;
  const matches = sanctions?.matches || [];
  const shown = matches.slice(0, MAX_MATCHES);
  const counts = (facts_?.counts || {}) as Partial<Record<FactFamily, number>>;

  return (
    <article className="pr-report" aria-label="Uzņēmuma atskaite drukāšanai">
      <header className="pr-head">
        <p className="pr-brand">Salikums · uzņēmuma atskaite</p>
        <h1>{companyInsightName(company)}</h1>
        <p className="pr-lead">
          {statusLabel(company.status)} · {id}
          {company.legal_form ? ` · ${company.legal_form}` : ""}
          {data.vat
            ? ` · ${data.vat.active ? "PVN maksātājs" : "Izslēgts no PVN reģistra"}`
            : ""}
        </p>
        {company.address && <p className="pr-lead">{company.address}</p>}
        {company.industry && (
          <p className="pr-lead">
            {company.industry_label || `NACE ${company.industry}`}
            {company.industry_label ? ` · NACE ${company.industry}` : ""}
          </p>
        )}
      </header>

      <section>
        <h2>Rekvizīti</h2>
        <dl className="pr-facts">
          {facts
            .filter(([, value]) => value)
            .map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
        </dl>
      </section>

      {!selected && (
        <section>
          <h2>Finanses</h2>
          <p className="pr-note">
            Šajā datu kopijā gada pārskati nav pieejami.
          </p>
        </section>
      )}

      {selected && (
        <section>
          <h2>Finanses</h2>
          <p className="pr-meta">
            UR gada pārskati · {periodLabel(selected)} ·{" "}
            {reportLabel(selected.type)} · {selected.currency}
            {previous ? ` · salīdzinājums ar ${periodLabel(previous)}` : ""}
          </p>
          <div className="pr-charts">
            {metrics.map(([key, label]) => (
              <Bars
                key={key}
                reports={series}
                metric={key}
                label={label}
                selected={selected}
              />
            ))}
          </div>
          <table className="pr-table">
            <thead>
              <tr>
                <th>Gads</th>
                <th>Apgrozījums</th>
                <th>Peļņa pēc nodokļiem</th>
                <th>Aktīvi</th>
                <th>Pašu kapitāls</th>
                <th>Darbinieki</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} data-selected={r.id === selected.id}>
                  <th scope="row">{periodLabel(r)}</th>
                  <td>{money(r.turnover, r.currency)}</td>
                  <td>{money(r.profit_after_tax, r.currency)}</td>
                  <td>{money(r.assets, r.currency)}</td>
                  <td>{money(r.equity, r.currency)}</td>
                  <td>{number(r.employees)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {(highlights.length > 0 ||
        flags.length > 0 ||
        altman ||
        signals.length > 0) && (
        <section>
          <h2>Svarīgākais</h2>
          <ul className="pr-list">
            {flags.map((flag) => (
              <li key={flag.family}>
                {flag.text}
                <span className="pr-note">
                  {flag.period}
                  {flag.source
                    ? ` · ${flag.source.title}, ${flag.source.publisher}, ${factSourceCaption(flag.source)}`
                    : ""}
                </span>
              </li>
            ))}
            {highlights.map((h) => (
              <li key={h.kind}>
                {h.text}
                <span className="pr-note">
                  {h.period} · {h.formula}: {h.result}
                </span>
              </li>
            ))}
          </ul>
          {unavailable.length > 0 && (
            <p className="pr-note">
              Nav pietiekamu datu: {unavailable.join("; ")}.
            </p>
          )}
          {altman && (
            <p className="pr-block">
              <strong>
                Altman Z″ = {scoreText(altman.score)} ·{" "}
                {zoneLabels[altman.zone]}
              </strong>{" "}
              ({periodLabel(altman.report)}). Z″ = 6,56·X1 + 3,26·X2 + 6,72·X3 +
              1,05·X4;{" "}
              {altman.terms
                .map((t) => `${t.key.toUpperCase()} = ${ratioText(t.ratio)}`)
                .join(", ")}
              . Statistisks rādītājs, nevis kredītreitings; modelis izstrādāts
              ASV uzņēmumiem un Latvijas uzņēmumiem nav validēts. Pašu kapitāls
              bez pamatkapitāla aizstāj nesadalīto peļņu, jo UR atvērtajos datos
              tā nav.
            </p>
          )}
          {signals.length > 0 && (
            <>
              <h3>Signāli · {number(signals.length)}</h3>
              <ul className="pr-list">
                {signals.map((s) => (
                  <li key={s.key}>
                    {s.text}
                    <span className="pr-note">{s.source}</span>
                  </li>
                ))}
              </ul>
              <p className="pr-note">
                Skaits parāda avotus, kuros ir ieraksti; tas nav vērtējums.
              </p>
            </>
          )}
        </section>
      )}

      <section>
        <h2>Cilvēki un īpašnieki</h2>
        {people.groups.length ? (
          <>
            <ul className="pr-people">
              {people.groups.slice(0, MAX_PEOPLE).map((person) => (
                <li key={person.id}>
                  <strong>{person.name}</strong>
                  {person.roles.map((role, index) => (
                    <span key={`${role.source_kind}:${role.id}:${index}`}>
                      {roleLabel(role)}
                      {[roleDetails(role), roleDate(role)].filter(Boolean)
                        .length
                        ? ` (${[roleDetails(role), roleDate(role)].filter(Boolean).join(" · ")})`
                        : ""}
                    </span>
                  ))}
                </li>
              ))}
            </ul>
            {people.groups.length > MAX_PEOPLE && (
              <p className="pr-note">
                Un vēl {number(people.groups.length - MAX_PEOPLE)} ieraksti
                tiešsaistes profilā.
              </p>
            )}
          </>
        ) : (
          <p className="pr-note">Šajā datu kopijā nav ierakstu.</p>
        )}
      </section>

      <section>
        <h2>Oficiālie reģistru ieraksti</h2>
        {facts_?.available && factCount(facts_) > 0 ? (
          <>
            <ul className="pr-list">
              {(Object.keys(counts) as FactFamily[])
                .filter((family) => counts[family])
                .map((family) => (
                  <li key={family}>
                    {familyTitles[family]}: {number(counts[family])}{" "}
                    {plural(counts[family] || 0, "ieraksts", "ieraksti")}
                    {flags
                      .filter((flag) => flag.family === family)
                      .flatMap((flag) => flag.items)
                      .slice(0, 3)
                      .map((item) => (
                        <span className="pr-note" key={item.id}>
                          {factLine(item)}
                        </span>
                      ))}
                  </li>
                ))}
            </ul>
            <p className="pr-note">
              Avoti:{" "}
              {facts_.sources
                .map(
                  (s) =>
                    `${s.title} (${s.publisher}, ${s.licence_id}; ${factSourceCaption(s)})`,
                )
                .join("; ")}
              .
            </p>
          </>
        ) : (
          <p className="pr-note">
            Šajā datu kopijā ieraksti nav atrasti. Ierakstu neesamība nav
            apliecinājums risku neesamībai.
          </p>
        )}
        {rating && (
          <p className="pr-note">
            VID reitings {rating.value}: {rating.description} · {rating.date}
          </p>
        )}
        {tax && (
          <p className="pr-note">
            VID nodokļi {tax.year}. gadā: samaksāti {money(tax.total_paid)};
            vidēji nodarbināti {number(tax.employees)}.
          </p>
        )}
      </section>

      {data.sanctions_lists && (
        <section>
          <h2>Sankciju saraksti</h2>
          {loaded === undefined && (
            <p className="pr-note">Pārbaude tiek ielādēta…</p>
          )}
          {loaded === null && (
            <p className="pr-note">
              Sankciju sarakstu pārbaudi neizdevās ielādēt; tā nav iekļauta
              atskaitē.
            </p>
          )}
          {loaded && !loaded.available && (
            <p className="pr-note">Sankciju saraksti vēl nav importēti.</p>
          )}
          {sanctions && (
            <>
              <p>
                Uzņēmums, iepriekšējie nosaukumi, amatpersonas, dalībnieki,
                akcionāri un patiesie labuma guvēji pārbaudīti pret:{" "}
                {checkedLists(sanctions.checked).replace(/\.$/, "")}. Rezultāts:{" "}
                {listCounts(sanctions.counts)}.
              </p>
              {shown.length > 0 && (
                <ul className="pr-list">
                  {shown.map((match) => (
                    <li
                      key={`${match.entry.id}:${match.subject.role}:${match.subject.name}`}
                    >
                      {match.entry.name} · {matchLabel(match)}
                      <span className="pr-note">
                        {confirmed(match)
                          ? ""
                          : `${match.subject.role_label}: ${match.subject.name} · `}
                        {sanctions.checked.find(
                          (s) => s.key === match.entry.source,
                        )?.short_title || match.entry.source}
                        {match.entry.regimes.length
                          ? ` · ${match.entry.regimes.join(", ")}`
                          : ""}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              {matches.length > shown.length && (
                <p className="pr-note">
                  Un vēl {number(matches.length - shown.length)} sakritības
                  tiešsaistes profilā.
                </p>
              )}
              {hiddenNote(sanctions.counts.hidden) && (
                <p className="pr-note">{hiddenNote(sanctions.counts.hidden)}</p>
              )}
              <p className="pr-note">
                Iespējama vārda sakritība nav apstiprinājums, ka tā ir viena un
                tā pati persona vai uzņēmums.
              </p>
            </>
          )}
        </section>
      )}

      {(contracts.supplier.contracts > 0 ||
        contracts.buyer.contracts > 0 ||
        activity?.open_tenders ||
        activity?.bids ||
        activity?.offer_lots) && (
        <section>
          <h2>Publiskie iepirkumi</h2>
          <ul className="pr-list">
            {[
              ["Piegādātājs", contracts.supplier],
              ["Pasūtītājs", contracts.buyer],
            ].map(([role, side]) =>
              typeof side === "string" || side.contracts === 0 ? null : (
                <li key={role as string}>
                  {role as string}: {contractsText(side)}
                  {side.eur !== null &&
                    `, norādīto EUR vērtību summa ${money(side.eur)}`}
                  {side.unvalued > 0 &&
                    `; ${number(side.unvalued)} bez EUR vērtības`}
                </li>
              ),
            )}
            {activity?.open_tenders ? (
              <li>
                Atvērtie konkursi kā pasūtītājam:{" "}
                {number(activity.open_tenders)}
              </li>
            ) : null}
            {activity?.bids ? (
              <li>EIS piedāvājumi: {number(activity.bids)}</li>
            ) : null}
            {activity?.offer_lots ? (
              <li>Saņemtie piedāvājumi: {number(activity.offer_lots)} daļas</li>
            ) : null}
          </ul>
          <p className="pr-note">
            Avots: EIS un IUB atvērtie dati. Līgumi ar vairākām daļām skaitīti
            vienreiz.
          </p>
        </section>
      )}

      <section className="pr-sources">
        <h2>Datu avoti un robežas</h2>
        <p>
          Datu kopija: {date(coverage.snapshot_at)} Kopijas datums nenorāda, kad
          mainījies katrs ieraksts; aktuālo informāciju pārbaudi pirmavotā.
        </p>
        <ul className="pr-list pr-compact">
          {sourceGroups.map((group) => (
            <li key={group.key}>
              {group.names.join(", ")}
              <span className="pr-note">{group.where}</span>
            </li>
          ))}
        </ul>
        <ul className="pr-list pr-compact">
          {coverage.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      </section>

      <footer className="pr-footer">
        Salikums · {url} · datu kopija {date(coverage.snapshot_at)} · sagatavots{" "}
        {date(new Date().toISOString())}
      </footer>
    </article>
  );
}

/**
 * "Drukāt / PDF": renders a compact report of the company and opens the
 * browser's print dialog (save as PDF there). The report is mounted only while
 * printing, also for Ctrl+P, and the screen is hidden by `print-report.css`.
 */
export default function PrintReportAction({
  data,
  facts,
  series,
  selected,
  className = "button",
  compact = false,
}: {
  data: Profile;
  facts: [string, string | null | undefined][];
  series: Financial[];
  selected?: Financial;
  className?: string;
  /** Icon only; the label stays as the accessible name and tooltip. */
  compact?: boolean;
}) {
  const id = data.company.registration_number;
  const [mounted, setMounted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [sanctions, setSanctions] = useState<Sanctions>(undefined);
  const load = useCallback(async () => {
    if (!data.sanctions_lists) return;
    const body = await loadCompanySanctions(id);
    setSanctions(body);
    return body;
  }, [id, data.sanctions_lists]);

  // Loaded ahead of time so that Ctrl+P finds the screening ready.
  useEffect(() => {
    void load();
  }, [load]);
  useEffect(() => {
    const before = () => flushSync(() => setMounted(true));
    const after = () => {
      setMounted(false);
      setBusy(false);
    };
    window.addEventListener("beforeprint", before);
    window.addEventListener("afterprint", after);
    return () => {
      window.removeEventListener("beforeprint", before);
      window.removeEventListener("afterprint", after);
    };
  }, []);
  useEffect(() => {
    document.documentElement.classList.toggle("print-report-active", mounted);
    return () =>
      document.documentElement.classList.remove("print-report-active");
  }, [mounted]);

  const print = async () => {
    setBusy(true);
    await load();
    flushSync(() => setMounted(true));
    window.print();
  };
  return (
    <>
      <button
        className={className}
        onClick={print}
        disabled={busy}
        aria-label={compact ? "Drukāt / PDF" : undefined}
        title={compact ? "Drukāt / PDF" : undefined}
      >
        <Printer size={compact ? 16 : 14} aria-hidden="true" />
        {!compact && "Drukāt / PDF"}
      </button>
      {mounted &&
        createPortal(
          <div className="print-report-root">
            <PrintReport
              data={data}
              facts={facts}
              series={series}
              selected={selected}
              loaded={sanctions}
            />
          </div>,
          document.body,
        )}
    </>
  );
}
