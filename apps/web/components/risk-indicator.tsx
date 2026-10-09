"use client";
import { useEffect, useMemo, useState } from "react";
import { ChevronDown, CircleAlert, Gauge } from "lucide-react";
import type { Financial, Profile } from "@/lib/types";
import {
  ALTMAN_VERSION,
  GREY,
  SAFE,
  WEIGHTS,
  altmanZ,
  ratioText,
  scoreText,
  zoneLabels,
  zoneOf,
  type CapitalRow,
} from "@/lib/risk-indicator";
import { companySignals } from "@/lib/signals";
import { loadCompanySanctions } from "@/lib/company-sanctions-load";
import { checkedLists, type CompanySanctions } from "@/lib/sanctions";
import { periodLabel, signedNumber } from "@/lib/financial-highlights";
import { statementName } from "@/lib/financial";
import { date, number, plural, reportLabel } from "@/lib/format";
import highlights from "./financial-highlights.module.css";
import styles from "./risk-indicator.module.css";

const sourceUrl = "https://data.gov.lv/dati/dataset/gada-parskatu-finansu-dati";
const SCALE_MAX = 4;
const position = (score: number) =>
  `${Math.min(100, Math.max(0, (score / SCALE_MAX) * 100))}%`;

/** Sanctions-list match counts, fetched once for the signal count. */
function useSanctions(company: string, enabled: boolean) {
  const [result, setResult] = useState<CompanySanctions | null>(null);
  useEffect(() => {
    if (!enabled) return;
    let current = true;
    loadCompanySanctions(company).then((body) => {
      if (current && body?.available) setResult(body);
    });
    return () => {
      current = false;
    };
  }, [company, enabled]);
  return result;
}

function ZoneScale({ score }: { score: number }) {
  return (
    <div
      className={styles.scale}
      role="img"
      aria-label={`Z″ ${scoreText(score)}: ${zoneLabels[zoneOf(score)]}`}
    >
      <div className={styles.track}>
        <span data-zone="distress" style={{ flex: GREY }} />
        <span data-zone="grey" style={{ flex: SAFE - GREY }} />
        <span data-zone="safe" style={{ flex: SCALE_MAX - SAFE }} />
        <i style={{ left: position(score) }} />
      </div>
      <div className={styles.limits} aria-hidden="true">
        <span style={{ flex: GREY }}>Grūtību &lt; {number(GREY, 1)}</span>
        <span style={{ flex: SAFE - GREY }}>
          Pelēkā {number(GREY, 1)}–{number(SAFE, 1)}
        </span>
        <span style={{ flex: SCALE_MAX - SAFE }}>
          Drošā &gt; {number(SAFE, 1)}
        </span>
      </div>
    </div>
  );
}

const open = (
  event: React.MouseEvent<HTMLAnchorElement>,
  action: () => void,
) => {
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  action();
};

/**
 * The Altman Z″ indicator for the selected report and a count of existing
 * official flags. Both stay out of the way: nothing renders without data.
 */
export default function RiskIndicator({
  data,
  selected,
  onOpenReport,
  onOpenSection,
}: {
  data: Profile;
  selected?: Financial;
  onOpenReport: (id: string) => void;
  onOpenSection: (key: string) => void;
}) {
  const id = data.company.registration_number;
  const capital = data.sections.find((s) => s.id === "equity_capitals")
    ?.rows as CapitalRow[] | undefined;
  const altman = useMemo(
    () => altmanZ(selected, data.financials, data.company.industry, capital),
    [selected, data.financials, data.company.industry, capital],
  );
  const sanctions = useSanctions(id, Boolean(data.sanctions_lists));
  const signals = companySignals(
    data,
    selected,
    sanctions
      ? { counts: sanctions.counts, lists: checkedLists(sanctions.checked) }
      : null,
  );
  if (!altman && !signals.length) return null;
  const r = altman?.report;
  const filed = String(r?.raw?.metadata?.created_at || "");
  return (
    <>
      {altman && r && (
        <section
          className={highlights.highlights}
          aria-labelledby="risk-title"
          data-rule-version={ALTMAN_VERSION}
        >
          <div className={highlights.heading}>
            <h2 id="risk-title">Statistiskais rādītājs</h2>
            <span>
              {periodLabel(r)} · {reportLabel(r.type)} · {r.currency}
            </span>
          </div>
          <ul className={highlights.list}>
            <li data-tone={altman.zone === "distress" ? "negative" : undefined}>
              <details className={highlights.item}>
                <summary>
                  <Gauge
                    size={15}
                    aria-hidden={true}
                    className={highlights.icon}
                  />
                  <span className={highlights.text}>
                    Altman Z″ = {scoreText(altman.score)} ·{" "}
                    {zoneLabels[altman.zone]}
                  </span>
                  <span className={highlights.period}>{periodLabel(r)}</span>
                  <span className={highlights.how}>
                    Kā aprēķināts
                    <ChevronDown size={13} aria-hidden="true" />
                  </span>
                </summary>
                <div className={highlights.panel}>
                  <ZoneScale score={altman.score} />
                  <p className={highlights.formula}>
                    Z″ = {number(WEIGHTS.x1, 2)}·X1 + {number(WEIGHTS.x2, 2)}·X2
                    + {number(WEIGHTS.x3, 2)}·X3 + {number(WEIGHTS.x4, 2)}·X4
                  </p>
                  {altman.terms.map((term) => (
                    <div key={term.key} className={styles.term}>
                      <p className={highlights.formula}>
                        <strong>{term.key.toUpperCase()}</strong> · {term.name}:{" "}
                        {term.expression}
                      </p>
                      <table className={highlights.inputs}>
                        <caption className="sr-only">
                          {term.key.toUpperCase()} dati
                        </caption>
                        <thead>
                          <tr>
                            <th scope="col">Posteņis</th>
                            <th scope="col">Datums vai periods</th>
                            <th scope="col">Vērtība</th>
                          </tr>
                        </thead>
                        <tbody>
                          {term.inputs.map((input) => (
                            <tr key={input.field}>
                              <th scope="row">
                                {input.label}
                                <small>
                                  {input.origin || statementName(input.field)}
                                </small>
                              </th>
                              <td>{input.period}</td>
                              <td>
                                {signedNumber(
                                  input.value,
                                  Number.isInteger(input.value) ? 0 : 2,
                                )}{" "}
                                {r.currency}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                      <p className={highlights.formula}>
                        {term.key.toUpperCase()} = {ratioText(term.ratio)}; ×{" "}
                        {number(term.weight, 2)} ={" "}
                        {signedNumber(term.contribution, 3)}
                      </p>
                    </div>
                  ))}
                  <p className={highlights.formula}>
                    <strong>
                      Z″ ={" "}
                      {altman.terms
                        .map((t) => signedNumber(t.contribution, 3))
                        .join(" + ")
                        .replace(/\+ −/g, "− ")}{" "}
                      = {scoreText(altman.score)}
                    </strong>
                  </p>
                  <p className={highlights.note}>
                    Zonu robežas: virs {number(SAFE, 1)} drošā zona,{" "}
                    {number(GREY, 1)}–{number(SAFE, 1)} pelēkā zona, zem{" "}
                    {number(GREY, 1)} grūtību zona. Nosaukumus devis modeļa
                    autors; tie nav vērtējums par šo uzņēmumu.
                  </p>
                  {altman.notes.map((note) => (
                    <p className={highlights.note} key={note}>
                      {note}
                    </p>
                  ))}
                  <p className={highlights.note}>
                    Altman Z″ (1995) izstrādāts ASV uzņēmumu datiem. Latvijas
                    uzņēmumiem Salikums to vēl nav validējis, tāpēc rādītājs var
                    neatbilst faktiskajam maksātspējas riskam. Tas ir
                    statistisks rādītājs, nevis kredītreitings vai ieteikums.
                  </p>
                  <ul
                    className={highlights.sources}
                    aria-label="Avota pārskats"
                  >
                    <li>
                      {date(r.period_start)}–{date(r.period_end)} ·{" "}
                      {reportLabel(r.type)} · {r.currency}
                      {/^\d{4}-\d{2}-\d{2}/.test(filed) &&
                        ` · iesniegts ${date(filed.slice(0, 10))}`}{" "}
                      ·{" "}
                      <a href={sourceUrl} target="_blank" rel="noreferrer">
                        {r.source}
                      </a>
                      , pārskats {r.id} ·{" "}
                      <a
                        href="?section=reports#details"
                        onClick={(event) =>
                          open(event, () => onOpenReport(r.id))
                        }
                      >
                        Atvērt pārskatu
                      </a>
                    </li>
                  </ul>
                </div>
              </details>
            </li>
          </ul>
          <p className={highlights.gaps}>
            Statistisks rādītājs no viena gada pārskata, nevis kredītreitings.
            Latvijas uzņēmumiem nav validēts.
          </p>
        </section>
      )}
      {signals.length > 0 && (
        <section
          className={highlights.highlights}
          aria-labelledby="signals-title"
        >
          <div className={highlights.heading}>
            <h2 id="signals-title">Signāli · {number(signals.length)}</h2>
            <span>
              oficiālo avotu {plural(signals.length, "ieraksts", "ieraksti")}
            </span>
          </div>
          <ul className={highlights.list}>
            {signals.map((signal) => (
              <li
                key={signal.key}
                data-tone="negative"
                className={styles.signal}
              >
                <CircleAlert
                  size={15}
                  aria-hidden={true}
                  className={highlights.icon}
                />
                <span className={highlights.text}>{signal.text}</span>
                <span className={highlights.period}>{signal.source}</span>
                <a
                  className={highlights.how}
                  href={`?section=${signal.topic}#details`}
                  onClick={(event) =>
                    open(event, () => onOpenSection(signal.topic))
                  }
                >
                  Skatīt
                </a>
              </li>
            ))}
          </ul>
          <p className={highlights.gaps}>
            Skaits parāda avotus, kuros ir ieraksti; tas nav vērtējums. Ierakstu
            neesamība nav apliecinājums risku neesamībai.
          </p>
        </section>
      )}
    </>
  );
}
