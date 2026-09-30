"use client";

import { useId, useState } from "react";
import { Info } from "lucide-react";
import Select from "./select";
import type { Financial } from "@/lib/types";
import { date, money, reportLabel } from "@/lib/format";
import {
  statementGroups,
  statementScale,
  type StatementKind,
} from "@/lib/financial-statements";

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

export default function CompleteReports({ reports }: { reports: Financial[] }) {
  const [selected, setSelected] = useState(reports[0]?.id || "");
  const [tab, setTab] = useState<StatementKind>("balance");
  const id = useId();
  const report = reports.find((r) => r.id === selected) || reports[0];
  if (!report)
    return <p className="empty-inline">Gada pārskati nav pieejami.</p>;
  const groups = statementGroups(report, tab);
  const scale = statementScale(report);
  const period = `${date(report.period_start)}–${date(report.period_end)}`;
  const multipleTypes = new Set(reports.map((r) => r.type)).size > 1;
  const multipleCurrencies = new Set(reports.map((r) => r.currency)).size > 1;
  const needsContext =
    report.period_start !== `${report.year}-01-01` ||
    report.period_end !== `${report.year}-12-31`;
  const currency =
    report.currency === "UNKNOWN" ? "Valūta nav norādīta" : report.currency;

  return (
    <>
      <div className="chart-toolbar">
        <Select
          label="Pārskata gads"
          value={report.id}
          onValueChange={setSelected}
          options={reports.map((r) => {
            const showPeriod =
              r.period_start !== `${r.year}-01-01` ||
              r.period_end !== `${r.year}-12-31` ||
              reports.filter(
                (other) =>
                  other.year === r.year &&
                  other.type === r.type &&
                  other.currency === r.currency,
              ).length > 1;
            return {
              value: r.id,
              label: [
                r.year,
                multipleTypes && reportType(r.type),
                showPeriod && `${date(r.period_start)}–${date(r.period_end)}`,
                multipleCurrencies &&
                  (r.currency === "UNKNOWN"
                    ? "Valūta nav norādīta"
                    : r.currency),
              ]
                .filter(Boolean)
                .join(" · "),
              triggerLabel: [r.year, multipleTypes && reportLabel(r.type)]
                .filter(Boolean)
                .join(" · "),
            };
          })}
        />
      </div>
      {needsContext && <p className="statement-context">{period}</p>}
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
            aria-selected={tab === key}
            aria-controls={`${id}-panel`}
            tabIndex={tab === key ? 0 : -1}
            onClick={() => setTab(key)}
            onKeyDown={(event) => {
              const next =
                event.key === "ArrowRight"
                  ? (index + 1) % tabs.length
                  : event.key === "ArrowLeft"
                    ? (index + tabs.length - 1) % tabs.length
                    : event.key === "Home"
                      ? 0
                      : event.key === "End"
                        ? tabs.length - 1
                        : null;
              if (next === null) return;
              event.preventDefault();
              setTab(tabs[next].key);
              document.getElementById(`${id}-${tabs[next].key}`)?.focus();
            }}
          >
            {title}
          </button>
        ))}
      </div>
      <div
        id={`${id}-panel`}
        role="tabpanel"
        aria-labelledby={`${id}-${tab}`}
        tabIndex={0}
        className="statement-panel"
      >
        {groups.length > 0 ? (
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
                        {money(
                          row.value,
                          report.currency === "UNKNOWN" ? "" : report.currency,
                        )}
                      </dd>
                    </div>
                  ))}
                </dl>
              </section>
            ))}
          </div>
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
      <details className="statement-info" key={report.id}>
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
            <dd>{period}</dd>
          </div>
          <div>
            <dt>Veids</dt>
            <dd>{reportType(report.type)}</dd>
          </div>
          <div>
            <dt>Valūta</dt>
            <dd>{currency}</dd>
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
    </>
  );
}
