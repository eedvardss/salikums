import {
  ChevronDown,
  CircleMinus,
  Coins,
  Info,
  MoveRight,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import type { Financial } from "@/lib/types";
import {
  financialHighlights,
  periodLabel,
  signedNumber,
  HIGHLIGHT_VERSION,
  type Highlight,
} from "@/lib/financial-highlights";
import { statementName } from "@/lib/financial";
import { date, reportLabel } from "@/lib/format";
import styles from "./financial-highlights.module.css";

const sourceUrl = "https://data.gov.lv/dati/dataset/gada-parskatu-finansu-dati";

function Icon({ highlight }: { highlight: Highlight }) {
  const props = { size: 15, "aria-hidden": true, className: styles.icon };
  switch (highlight.kind) {
    case "turnover_change":
    case "profit_change":
      return highlight.tone === "positive" ? (
        <TrendingUp {...props} />
      ) : highlight.tone === "negative" ? (
        <TrendingDown {...props} />
      ) : (
        <MoveRight {...props} />
      );
    case "losses":
      return <TrendingDown {...props} />;
    case "cash_to_current_liabilities":
      return <Coins {...props} />;
    case "extraordinary_dividends":
      return <Info {...props} />;
    default:
      return <CircleMinus {...props} />;
  }
}

const filed = (r: Financial) => {
  const value = String(r.raw?.metadata?.created_at || "");
  return /^\d{4}-\d{2}-\d{2}/.test(value) ? date(value.slice(0, 10)) : null;
};

/** Factual highlights for the report selected in the finance section. */
export default function FinancialHighlights({
  selected,
  reports,
  onOpenReport,
}: {
  selected: Financial;
  reports: Financial[];
  onOpenReport: (id: string) => void;
}) {
  const { highlights, unavailable } = financialHighlights(selected, reports);
  return (
    <section
      className={styles.highlights}
      aria-labelledby="highlights-title"
      data-rule-version={HIGHLIGHT_VERSION}
    >
      <div className={styles.heading}>
        <h2 id="highlights-title">Svarīgākais</h2>
        <span>
          {periodLabel(selected)} · {reportLabel(selected.type)} ·{" "}
          {selected.currency}
        </span>
      </div>
      {highlights.length > 0 ? (
        <ul className={styles.list}>
          {highlights.map((h) => (
            <li key={`${h.kind}-${selected.id}`} data-tone={h.tone}>
              <details className={styles.item}>
                <summary>
                  <Icon highlight={h} />
                  <span className={styles.text}>{h.text}</span>
                  <span className={styles.period}>{h.period}</span>
                  <span className={styles.how}>
                    Kā aprēķināts
                    <ChevronDown size={13} aria-hidden="true" />
                  </span>
                </summary>
                <div className={styles.panel}>
                  <p className={styles.formula}>{h.formula}</p>
                  <p className={styles.formula}>{h.result}</p>
                  <table className={styles.inputs}>
                    <caption className="sr-only">Aprēķina dati</caption>
                    <thead>
                      <tr>
                        <th scope="col">Posteņis</th>
                        <th scope="col">Datums vai periods</th>
                        <th scope="col">Vērtība</th>
                      </tr>
                    </thead>
                    <tbody>
                      {h.inputs.map((input) => (
                        <tr key={`${input.field}-${input.reportId}`}>
                          <th scope="row">
                            {input.label}
                            <small>{statementName(input.field)}</small>
                          </th>
                          <td>{input.period}</td>
                          <td>
                            {signedNumber(
                              input.value,
                              Number.isInteger(input.value) ? 0 : 2,
                            )}{" "}
                            {input.currency}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {h.notes.map((note) => (
                    <p className={styles.note} key={note}>
                      {note}
                    </p>
                  ))}
                  <ul className={styles.sources} aria-label="Avota pārskati">
                    {h.reports.map((r) => (
                      <li key={r.id}>
                        {date(r.period_start)}–{date(r.period_end)} ·{" "}
                        {reportLabel(r.type)} · {r.currency}
                        {filed(r) && <> · iesniegts {filed(r)}</>} ·{" "}
                        <a href={sourceUrl} target="_blank" rel="noreferrer">
                          {r.source}
                        </a>
                        , pārskats {r.id} ·{" "}
                        <a
                          href="?section=reports#details"
                          onClick={(event) => {
                            if (
                              event.metaKey ||
                              event.ctrlKey ||
                              event.shiftKey ||
                              event.altKey
                            )
                              return;
                            event.preventDefault();
                            onOpenReport(r.id);
                          }}
                        >
                          Atvērt pārskatu
                        </a>
                      </li>
                    ))}
                  </ul>
                </div>
              </details>
            </li>
          ))}
        </ul>
      ) : (
        <p className={styles.empty}>
          Šim pārskatam nav aprēķināmu izceļamu faktu.
        </p>
      )}
      {unavailable.length > 0 && (
        <p className={styles.gaps}>
          Nav pietiekamu datu: {unavailable.join("; ")}.
        </p>
      )}
    </section>
  );
}
