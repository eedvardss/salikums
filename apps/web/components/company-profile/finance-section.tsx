import { useState } from "react";
import type { Financial } from "@shared/lib/types";
import type { Wages } from "@shared/lib/wages";
import type { RegisterFact } from "@shared/lib/register-facts";
import { number, reportLabel } from "@shared/lib/format";
import { periodCaption } from "@shared/lib/financial";
import { wageForYear } from "@shared/lib/wages";
import Select from "@shared/components/select";
import SlidingSwitch from "@/components/sliding-switch";
import IncomeSankey from "@shared/components/income-sankey";
import CompanyWages from "@/components/company-wages";
import { CompanyWageMetric } from "@/components/company-wages/wage-metric";
import {
  metrics,
  type Metric,
} from "@shared/components/company-profile/finance-metrics";
import { Trend } from "./finance-trend";
import type { ReportSelection } from "@shared/components/company-profile/use-report-selection";

/** Change against the previous comparable year: percent, or a head count for employees. */
function Change({
  report,
  previous,
  metric,
}: {
  report: Financial;
  previous?: Financial;
  metric: Metric;
}) {
  const a = report[metric],
    b = previous?.[metric];
  if (a == null || b == null || (metric !== "employees" && (b <= 0 || a < 0)))
    return null;
  const delta = metric === "employees" ? a - b : ((a - b) / b) * 100;
  return (
    <span className="centrs-change">
      <span
        className={
          metric === "profit_after_tax"
            ? delta < 0
              ? "negative"
              : "positive"
            : ""
        }
      >
        {delta > 0 ? "+" : ""}
        {number(delta, 1)}
        {metric === "employees" ? "" : "%"}
      </span>
      <span> pret {previous?.year}.</span>
    </span>
  );
}

/**
 * "Finanses": report pickers, the key figures of the chosen year with their change,
 * and one chart at a time (trend, Sankey or wages).
 */
export function FinanceSection({
  selection,
  wages,
  minWage,
}: {
  selection: ReportSelection;
  wages: Wages;
  minWage?: RegisterFact | null;
}) {
  const { types, type, currencies, currency, series, selected, previous } =
    selection;
  const [metric, setMetric] = useState<Metric>("turnover");
  const [chartView, setChartView] = useState<"trend" | "sankey" | "wages">(
    "trend",
  );
  return (
    <section className="centrs-finance">
      <div className="section-title">
        <h2>Finanses</h2>
        <div className="centrs-controls">
          {selected && chartView !== "wages" && (
            <SlidingSwitch label="Finanšu grafika veids">
              <button
                aria-pressed={chartView === "trend"}
                onClick={() => setChartView("trend")}
              >
                Dinamika
              </button>
              <button
                aria-pressed={chartView === "sankey"}
                onClick={() => setChartView("sankey")}
              >
                Sankey
              </button>
            </SlidingSwitch>
          )}
          {selected && (
            <span className="centrs-report-context">UR pārskats</span>
          )}
          {types.length > 1 && (
            <Select
              label="Pārskata veids"
              value={type}
              onValueChange={selection.chooseType}
              options={types.map((t) => ({
                value: t,
                label: reportLabel(t),
              }))}
            />
          )}{" "}
          {currencies.length > 1 && (
            <Select
              label="Valūta"
              value={currency}
              onValueChange={selection.chooseCurrency}
              options={currencies.map((t) => ({ value: t, label: t }))}
            />
          )}{" "}
          {selected && (
            <Select
              label="Pārskata gads"
              value={selected.id}
              onValueChange={selection.chooseYear}
              options={series.map((r) => ({
                value: r.id,
                label: periodCaption(r, series)
                  ? `${r.year} · ${periodCaption(r, series)}`
                  : String(r.year),
              }))}
            />
          )}
        </div>
      </div>
      {selected || wages.latest || wages.history.length ? (
        <div className="centrs-finance-layout">
          <div className="centrs-metrics">
            {selected &&
              metrics.map(([key, label]) => (
                <button
                  key={key}
                  className="centrs-metric"
                  aria-pressed={chartView !== "wages" && metric === key}
                  onClick={() => {
                    setMetric(key);
                    setChartView("trend");
                  }}
                >
                  <span>{label}</span>
                  <strong>
                    {number(selected[key])}
                    {key !== "employees" && selected[key] != null && (
                      <small>{selected.currency}</small>
                    )}
                  </strong>
                  <Change report={selected} previous={previous} metric={key} />
                </button>
              ))}
            <CompanyWageMetric
              point={wageForYear(wages, selected?.year)}
              minWage={minWage}
              year={selected?.year}
              selected={chartView === "wages" || !selected}
              onSelect={() => setChartView("wages")}
            />
          </div>
          <div className="centrs-chart-view">
            {chartView === "wages" || !selected ? (
              <CompanyWages
                wages={wages}
                year={selected?.year}
                minWage={minWage}
              />
            ) : (
              <>
                {chartView === "trend" ? (
                  <Trend reports={series} metric={metric} selected={selected} />
                ) : (
                  <IncomeSankey
                    report={selected}
                    caption={
                      <div className="centrs-chart-caption">
                        <span>Ieņēmumi → izmaksas un peļņa</span>
                      </div>
                    }
                  />
                )}
              </>
            )}
          </div>
        </div>
      ) : (
        <p className="empty-inline">
          Šajā datu kopijā gada pārskati nav pieejami.
        </p>
      )}
    </section>
  );
}
