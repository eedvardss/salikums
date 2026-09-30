"use client";

import { useMemo, useState } from "react";
import {
  LineChart,
  Line,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import { date, number } from "@/lib/format";
import {
  wageChartPoints,
  wageChange,
  wageChangeAmount,
  wagePeriod,
  wageUnavailable,
  wageValue,
  type WageChartPoint,
  type WagePoint,
  type Wages,
} from "@/lib/wages";

function changeText(point: WagePoint | null) {
  if (!point || point.status !== "estimated") return "";
  const amount = wageChangeAmount(point);
  const percent = point.change_percent == null ? "" : wageChange(point);
  return [amount, percent].filter(Boolean).join(" · ");
}

function unavailableLabel(point: WagePoint | null) {
  if (point?.status === "small_group") return "Mazāk par 3 darbiniekiem";
  return point ? "Aplēse nav pieejama" : "VID dati nav pieejami";
}

export function CompanyWageMetric({
  point,
  selected,
  onSelect,
}: {
  point: WagePoint | null;
  selected: boolean;
  onSelect: () => void;
}) {
  const available =
    point?.status === "estimated" && point.estimated_monthly_gross_eur != null;
  const change = wageChange(point);
  const changeDescription = changeText(point);
  return (
    <button
      className="centrs-metric company-wage-metric"
      aria-pressed={selected}
      aria-controls="company-wage-history"
      onClick={onSelect}
      title={
        available
          ? `${wagePeriod(point.period)} · ${wageValue(point)}${changeDescription && point.change_from ? ` · ${changeDescription} pret ${wagePeriod(point.change_from)}` : ""}`
          : wageUnavailable(point)
      }
    >
      <span>Bruto alga, aplēse · VID</span>
      <strong>
        {available ? `≈ ${number(point.estimated_monthly_gross_eur)}` : "—"}
        {available && <small>€/mēn.</small>}
      </strong>
      <span className="centrs-change company-wage-period">
        {point && wagePeriod(point.period)}
        {change && <span> · {change}</span>}
        {!available && (
          <span>
            {point ? " · " : ""}
            {unavailableLabel(point)}
          </span>
        )}
      </span>
    </button>
  );
}

function WageTooltip({ point }: { point: WagePoint }) {
  const change = changeText(point);
  return (
    <div className="financial-tooltip company-wage-tooltip">
      <span>{wagePeriod(point.period)} · VID</span>
      <strong>{wageValue(point)}</strong>
      {change && point.change_from && (
        <span>
          {change} pret {wagePeriod(point.change_from)}
        </span>
      )}
    </div>
  );
}

export default function CompanyWages({ wages }: { wages: Wages }) {
  const kinds = [...new Set(wages.history.map((point) => point.period_kind))];
  const [chosenKind, setKind] = useState<WagePoint["period_kind"]>(
    wages.latest?.period_kind || "quarter",
  );
  const kind = kinds.includes(chosenKind) ? chosenKind : kinds[0] || chosenKind;
  const rows = useMemo(
    () =>
      wages.history
        .filter((point) => point.period_kind === kind)
        .sort((a, b) => b.period.localeCompare(a.period)),
    [wages.history, kind],
  );
  const points = useMemo(
    () => wageChartPoints(wages.history, kind),
    [wages.history, kind],
  );
  const newest = rows[0] || null;
  const change = changeText(newest);
  const source = newest || wages.latest;
  return (
    <section
      className="company-wages"
      id="company-wage-history"
      aria-label="VID vidējās bruto algas aplēse un vēsture"
    >
      <div className="centrs-chart-caption">
        <span>Vidējā bruto alga, aplēse</span>
        <span>VID · juridiskā persona</span>
      </div>
      <div className="company-wage-toolbar">
        <div
          className="centrs-chart-switch"
          role="group"
          aria-label="VID algas vēstures periods"
        >
          {(["quarter", "annual"] as const)
            .filter((value) => kinds.includes(value))
            .map((value) => (
              <button
                key={value}
                aria-pressed={kind === value}
                onClick={() => setKind(value)}
              >
                {value === "quarter" ? "Pa ceturkšņiem" : "Pa gadiem"}
              </button>
            ))}
        </div>
        {newest && (
          <p className="company-wage-current">
            <span>{wagePeriod(newest.period)}</span>
            {change && newest.change_from && (
              <span>
                {change} pret {wagePeriod(newest.change_from)}
              </span>
            )}
          </p>
        )}
      </div>
      {points.some((point) => point.value != null) ? (
        <div
          className="centrs-plot"
          role="img"
          aria-label={`Vidējā bruto alga, aplēse EUR mēnesī ${kind === "quarter" ? "pa ceturkšņiem" : "pa gadiem"}; tabulas vēsture zem grafika`}
        >
          <ResponsiveContainer width="100%" height="100%">
            <LineChart
              data={points}
              margin={{ top: 10, right: 14, bottom: 0, left: 0 }}
            >
              <CartesianGrid vertical={false} stroke="#e9eeeb" />
              <XAxis
                dataKey="label"
                tickLine={false}
                axisLine={false}
                minTickGap={24}
                tick={{ fontSize: 11, fill: "#78817c" }}
              />
              <YAxis
                width={52}
                tickLine={false}
                axisLine={false}
                tickFormatter={(value: number) => number(value)}
                tick={{ fontSize: 11, fill: "#78817c" }}
                domain={[0, "auto"]}
              />
              <Tooltip
                isAnimationActive={false}
                content={({ active, payload }) => {
                  const value = payload?.[0]?.payload as
                    WageChartPoint | undefined;
                  return active && value?.point ? (
                    <WageTooltip point={value.point} />
                  ) : null;
                }}
              />
              <Line
                dataKey="value"
                type="linear"
                stroke="#1d6653"
                strokeWidth={2}
                connectNulls={false}
                isAnimationActive={false}
                dot={{
                  r: 2.5,
                  fill: "#1d6653",
                  stroke: "white",
                  strokeWidth: 1,
                }}
                activeDot={{ r: 4 }}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <p className="empty-inline company-wage-empty">
          {wageUnavailable(newest || wages.latest)}
        </p>
      )}
      <div className="company-wage-disclosures">
        {rows.length > 0 && (
          <details className="company-wage-details">
            <summary>Vēsture · {rows.length} periodi</summary>
            <div
              className="company-wage-table-scroll"
              role="region"
              tabIndex={0}
              aria-label="Algas aplēses vēstures tabula"
            >
              <table className="company-wage-table">
                <thead>
                  <tr>
                    <th>VID periods</th>
                    <th>Bruto, €/mēn.</th>
                    <th>Izmaiņa</th>
                    <th>VID darbinieki</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((point) => (
                    <tr key={point.period}>
                      <th scope="row">{wagePeriod(point.period)}</th>
                      <td title={wageUnavailable(point)}>
                        {point.status === "estimated" ? (
                          `≈ ${number(point.estimated_monthly_gross_eur)}`
                        ) : (
                          <span className="company-wage-unavailable">
                            {unavailableLabel(point)}
                          </span>
                        )}
                      </td>
                      <td
                        title={
                          point.change_from
                            ? `Pret ${wagePeriod(point.change_from)}`
                            : undefined
                        }
                      >
                        {changeText(point) || "—"}
                      </td>
                      <td>{number(point.employees)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        )}
        <details className="company-wage-details">
          <summary>Aprēķins un avots</summary>
          <div className="company-wage-method">
            <p>
              Aplēse no samaksātajām sociālajām iemaksām; tā nav uzņēmuma
              deklarētā vidējā alga vai neto alga.
            </p>
            <p>
              VSAOI ÷ kopējā standarta likme ÷ tā paša VID perioda vidējais
              darbinieku skaits ÷ 3 vai 12 mēneši.{" "}
              {source?.standard_contribution_rate != null && (
                <>
                  Likme: {number(source.standard_contribution_rate * 100, 2)}%.
                </>
              )}
            </p>
            <p>
              VID dati attiecas uz šo juridisko personu, arī tad, ja augšā
              izvēlēts konsolidētais UR pārskats. VID ceturkšņi un gadi nav
              atkarīgi no UR pārskata izvēles.
            </p>
            <p>
              Maksājumu kavējumi, parādi, korekcijas, atšķirīgas iemaksu likmes
              un nepilns darba laiks var ietekmēt rezultātu. Izmaiņa nenozīmē,
              ka katra darbinieka alga ir mainījusies. Trūkstoši periodi netiek
              savienoti; aplēses ar mazāk par 3 darbiniekiem nerādām.
            </p>
            {source && (
              <p className="company-wage-source">
                <a href={source.source_url} target="_blank" rel="noreferrer">
                  VID avots ↗
                </a>
                {source.method_source_url && (
                  <a
                    href={source.method_source_url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Iemaksu likme ↗
                  </a>
                )}
                <span>
                  Datu kopija:{" "}
                  {date(source.source_observed_at || source.snapshot_at)}
                </span>
              </p>
            )}
            {!!wages.invalid_period_records && (
              <p>
                {wages.invalid_period_records} avota ierakstiem periods nav
                nosakāms; tie nav iekļauti vēsturē.
              </p>
            )}
          </div>
        </details>
      </div>
    </section>
  );
}
