"use client";

import { useId, useState } from "react";
import { Info } from "lucide-react";
import Select from "@shared/components/select";
import type { Financial } from "@shared/lib/types";
import { date, money, reportLabel } from "@shared/lib/format";
import { coversCalendarYear } from "@shared/lib/financial";
import {
  statementGroups,
  statementScale,
  type StatementKind,
} from "@shared/lib/financial-statements";

const tabs: { key: StatementKind; title: string }[] = [
  { key: "balance", title: "Bilance" },
  { key: "income", title: "Peļņa / zaudējumi" },
  { key: "cash_flow", title: "Naudas plūsma" },
];
const reportType = (type: string) =>
  ({
    UGP: "Individuālais pārskats",
    individual: "Individuālais pārskats",
    UKGP: "Konsolidētais pārskats",
    consolidated: "Konsolidētais pārskats",
    BNAGP: "Biedrības, nodibinājuma vai arodbiedrības pārskats",
    legacy: "Vēsturiskais pārskats",
  })[type] || "Cits pārskats";
const currencyName = (report: Financial) =>
  report.currency === "UNKNOWN" ? "Valūta nav norādīta" : report.currency;
const reportPeriod = (report: Financial) =>
  `${date(report.period_start)}–${date(report.period_end)}`;

/** Picker entries: the year, plus only what is needed to tell the reports apart. */
function reportOptions(reports: Financial[]) {
  const multipleTypes = new Set(reports.map((r) => r.type)).size > 1;
  const multipleCurrencies = new Set(reports.map((r) => r.currency)).size > 1;
  return reports.map((r) => {
    const sameYear = reports.filter(
      (other) =>
        other.year === r.year &&
        other.type === r.type &&
        other.currency === r.currency,
    );
    const showPeriod = !coversCalendarYear(r) || sameYear.length > 1;
    return {
      value: r.id,
      label: [
        r.year,
        multipleTypes && reportType(r.type),
        showPeriod && reportPeriod(r),
        multipleCurrencies && currencyName(r),
      ]
        .filter(Boolean)
        .join(" · "),
      triggerLabel: [r.year, multipleTypes && reportLabel(r.type)]
        .filter(Boolean)
        .join(" · "),
    };
  });
}

/** Any annual report in full: balance sheet, income statement or cash flow. */
export default function CompleteReports({
  reports,
  initialId,
}: {
  reports: Financial[];
  initialId?: string;
}) {
  const [selected, setSelected] = useState(initialId || reports[0]?.id || "");
  const [tab, setTab] = useState<StatementKind>("balance");
  const id = useId();
  const report = reports.find((r) => r.id === selected) || reports[0];
  if (!report)
    return <p className="empty-inline">Gada pārskati nav pieejami.</p>;
  const groups = statementGroups(report, tab);
  const scale = statementScale(report);
  return (
    <>
      <div className="chart-toolbar">
        <Select
          label="Pārskata gads"
          value={report.id}
          onValueChange={setSelected}
          options={reportOptions(reports)}
        />
      </div>
      {!coversCalendarYear(report) && (
        <p className="statement-context">{reportPeriod(report)}</p>
      )}
      <StatementTabs id={id} selected={tab} onSelect={setTab} />
      <div
        id={`${id}-panel`}
        role="tabpanel"
        aria-labelledby={`${id}-${tab}`}
        tabIndex={0}
        className="statement-panel"
      >
        {groups.length > 0 ? (
          <StatementGroups groups={groups} currency={report.currency} />
        ) : (
          <p className="empty-inline">
            {scale === null
              ? "Summas nevar attēlot: avotā nav atpazīstama mērvienība."
              : tab === "cash_flow"
                ? "Šajā pārskatā naudas plūsmas dati nav pieejami."
                : "Šī pārskata daļas dati nav pieejami."}
          </p>
        )}
      </div>
      <ReportInfo key={report.id} report={report} scale={scale} />
    </>
  );
}

/** The tab a key moves to, wrapping at the ends; null for keys that do nothing. */
function tabAfterKey(key: string, index: number) {
  switch (key) {
    case "ArrowRight":
      return (index + 1) % tabs.length;
    case "ArrowLeft":
      return (index + tabs.length - 1) % tabs.length;
    case "Home":
      return 0;
    case "End":
      return tabs.length - 1;
    default:
      return null;
  }
}

function StatementTabs({
  id,
  selected,
  onSelect,
}: {
  /** Prefix of the tab and panel ids. */
  id: string;
  selected: StatementKind;
  onSelect: (kind: StatementKind) => void;
}) {
  return (
    <div
      className="statement-tabs"
      role="tablist"
      aria-label="Finanšu pārskata daļas"
    >
      {tabs.map(({ key, title }, index) => (
        <button
          key={key}
          type="button"
          role="tab"
          id={`${id}-${key}`}
          aria-selected={selected === key}
          aria-controls={`${id}-panel`}
          tabIndex={selected === key ? 0 : -1}
          onClick={() => onSelect(key)}
          onKeyDown={(event) => {
            const next = tabAfterKey(event.key, index);
            if (next === null) return;
            event.preventDefault();
            onSelect(tabs[next].key);
            document.getElementById(`${id}-${tabs[next].key}`)?.focus();
          }}
        >
          {title}
        </button>
      ))}
    </div>
  );
}

function StatementGroups({
  groups,
  currency,
}: {
  groups: ReturnType<typeof statementGroups>;
  currency: string;
}) {
  return (
    <div className="statement-groups">
      {groups.map((group) => (
        <section className="statement-group" key={group.title}>
          <h3>{group.title}</h3>
          <dl>
            {group.rows.map((row) => (
              <div
                key={row.key}
                className={row.emphasis ? "statement-total" : ""}
              >
                <dt>{row.label}</dt>
                <dd
                  className={
                    row.value < 0
                      ? "negative"
                      : row.emphasis === "profit" && row.value > 0
                        ? "positive"
                        : ""
                  }
                >
                  {money(row.value, currency === "UNKNOWN" ? "" : currency)}
                </dd>
              </div>
            ))}
          </dl>
        </section>
      ))}
    </div>
  );
}

function ReportInfo({
  report,
  scale,
}: {
  report: Financial;
  /** Units per source figure; null when the source does not state it. */
  scale: ReturnType<typeof statementScale>;
}) {
  return (
    <details className="statement-info">
      <summary>
        <Info size={13} /> Par pārskatu
      </summary>
      <dl>
        <div>
          <dt>Avots</dt>
          <dd>{report.source}</dd>
        </div>
        <div>
          <dt>Periods</dt>
          <dd>{reportPeriod(report)}</dd>
        </div>
        <div>
          <dt>Veids</dt>
          <dd>{reportType(report.type)}</dd>
        </div>
        <div>
          <dt>Valūta</dt>
          <dd>{currencyName(report)}</dd>
        </div>
        {scale !== null && (
          <div>
            <dt>Avota precizitāte</dt>
            <dd>
              {scale === 1000
                ? "Tūkstoši; summas pārrēķinātas vienībās"
                : "Vienības"}
            </dd>
          </div>
        )}
      </dl>
    </details>
  );
}
