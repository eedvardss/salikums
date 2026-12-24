import {
  ChevronDown,
  CircleAlert,
  CircleMinus,
  Coins,
  Info,
  MoveRight,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import type { Financial } from "@shared/lib/types";
import {
  financialHighlights,
  periodLabel,
  signedNumber,
  HIGHLIGHT_VERSION,
  type Highlight,
} from "@shared/lib/financial-highlights";
import { statementName } from "@shared/lib/financial";
import {
  factLine,
  factSourceCaption,
  type RegisterHighlight,
} from "@shared/lib/register-facts";
import { date, reportLabel } from "@shared/lib/format";
import { onPlainClick } from "@shared/lib/plain-click";
import PaneHeader from "./workbench/pane-header";
import styles from "./financial-highlights.module.css";
import {
  CalcFoot,
  CalcInputs,
  CalcPanel,
  CalcResult,
  calc,
} from "@shared/components/calc-panel";

const sourceUrl = "https://data.gov.lv/dati/dataset/gada-parskatu-finansu-dati";

function Icon({ highlight }: { highlight: Highlight }) {
  const props = { size: 16, "aria-hidden": true, className: styles.icon };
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

/** The date the report was submitted, when the source has one. */
const submittedOn = (r: Financial) => {
  const value = String(r.raw?.metadata?.created_at || "");
  return /^\d{4}-\d{2}-\d{2}/.test(value) ? date(value.slice(0, 10)) : null;
};

/** A dated fact published by an authority (VID, PTAC), with its source on demand. */
function RegisterItem({
  flag,
  onOpenRecords,
}: {
  flag: RegisterHighlight;
  onOpenRecords: () => void;
}) {
  return (
    <li data-tone="negative">
      <details className={styles.item}>
        <summary>
          <CircleAlert size={16} aria-hidden={true} className={styles.icon} />
          <span className={styles.text}>{flag.text}</span>
          <span className={styles.period}>{flag.period}</span>
          <span className={styles.how}>
            Avots
            <ChevronDown size={13} aria-hidden="true" />
          </span>
        </summary>
        <CalcPanel>
          <p>{flag.explanation}</p>
          <ul className={calc.sources} aria-label="Ieraksti">
            {flag.items.map((item) => (
              <li key={item.id}>{factLine(item)}</li>
            ))}
          </ul>
          {flag.source && (
            <CalcFoot>
              <p>
                <a
                  href={flag.source.dataset_url}
                  target="_blank"
                  rel="noreferrer"
                >
                  {flag.source.title}
                </a>{" "}
                · {flag.source.publisher} · {flag.source.licence_id} ·{" "}
                {factSourceCaption(flag.source)} · sasaistīts pēc reģistrācijas
                numura ·{" "}
                <a
                  href="?section=records#details"
                  onClick={(event) => onPlainClick(event, onOpenRecords)}
                >
                  Visi ieraksti
                </a>
              </p>
            </CalcFoot>
          )}
        </CalcPanel>
      </details>
    </li>
  );
}

/** One highlight, opening to its formula, inputs and source reports. */
function HighlightItem({
  highlight: h,
  onOpenReport,
}: {
  highlight: Highlight;
  onOpenReport: (id: string) => void;
}) {
  return (
    <li data-tone={h.tone}>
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
        <CalcPanel>
          <CalcResult formula={h.formula} result={h.result} />
          <CalcInputs
            caption="Aprēķina dati"
            inputs={h.inputs.map((input) => ({
              key: `${input.field}-${input.reportId}`,
              label: input.label,
              origin: statementName(input.field),
              period: input.period,
              value: `${signedNumber(
                input.value,
                Number.isInteger(input.value) ? 0 : 2,
              )} ${input.currency}`,
            }))}
          />
          <CalcFoot>
            {h.notes.map((note) => (
              <p key={note}>{note}</p>
            ))}
            <ul className={calc.sources} aria-label="Avota pārskati">
              {h.reports.map((r) => (
                <SourceReport
                  key={r.id}
                  report={r}
                  onOpen={() => onOpenReport(r.id)}
                />
              ))}
            </ul>
          </CalcFoot>
        </CalcPanel>
      </details>
    </li>
  );
}

function SourceReport({
  report,
  onOpen,
}: {
  report: Financial;
  onOpen: () => void;
}) {
  return (
    <li>
      {date(report.period_start)}–{date(report.period_end)} ·{" "}
      {reportLabel(report.type)} · {report.currency}
      {submittedOn(report) && <> · iesniegts {submittedOn(report)}</>} ·{" "}
      <a href={sourceUrl} target="_blank" rel="noreferrer">
        {report.source}
      </a>
      , pārskats {report.id} ·{" "}
      <a
        href="?section=reports#details"
        onClick={(event) => onPlainClick(event, onOpen)}
      >
        Atvērt pārskatu
      </a>
    </li>
  );
}

/** Factual highlights for the report selected in the finance section. */
export default function FinancialHighlights({
  selected,
  reports,
  flags = [],
  onOpenReport,
  onOpenRecords,
}: {
  selected?: Financial;
  reports: Financial[];
  /** Official register facts (VID, PTAC) shown first, independent of the report. */
  flags?: RegisterHighlight[];
  onOpenReport: (id: string) => void;
  onOpenRecords: () => void;
}) {
  const { highlights, unavailable } = selected
    ? financialHighlights(selected, reports)
    : { highlights: [], unavailable: [] };
  return (
    <section
      className={styles.highlights}
      aria-labelledby="highlights-title"
      data-rule-version={HIGHLIGHT_VERSION}
    >
      <PaneHeader
        id="highlights-title"
        title="Svarīgākais"
        meta={
          selected &&
          `${periodLabel(selected)} · ${reportLabel(selected.type)} · ${selected.currency}`
        }
      />
      {highlights.length + flags.length > 0 ? (
        <ul className={styles.list}>
          {flags.map((flag) => (
            <RegisterItem
              key={flag.family}
              flag={flag}
              onOpenRecords={onOpenRecords}
            />
          ))}
          {selected &&
            highlights.map((h) => (
              <HighlightItem
                key={`${h.kind}-${selected.id}`}
                highlight={h}
                onOpenReport={onOpenReport}
              />
            ))}
        </ul>
      ) : (
        <p className={styles.empty}>
          Šim pārskatam nav aprēķināmu izceļamu faktu.
        </p>
      )}
      {unavailable.length > 0 && (
        <details className={styles.rest}>
          <summary>
            Nav aprēķināts
            <ChevronDown size={12} aria-hidden="true" />
          </summary>
          <p>Nav pietiekamu datu: {unavailable.join("; ")}.</p>
        </details>
      )}
    </section>
  );
}
