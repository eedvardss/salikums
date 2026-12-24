import type { Financial } from "@shared/lib/types";
import { money, number, reportLabel } from "@shared/lib/format";
import {
  periodLabel,
  previousComparable,
} from "@shared/lib/financial-highlights";
import { barGeometry } from "@shared/lib/print-report";

const MAX_YEARS = 8;

const metrics = [
  ["turnover", "Apgrozījums"],
  ["profit_after_tax", "Peļņa pēc nodokļiem"],
  ["assets", "Aktīvi"],
  ["employees", "Darbinieki"],
] as const;

/** The chosen report in context: small charts and a table of the latest years. */
export function FinanceSection({
  selected,
  series,
}: {
  selected?: Financial;
  /** Reports of the same kind and currency, newest first. */
  series: Financial[];
}) {
  if (!selected)
    return (
      <section>
        <h2>Finanses</h2>
        <p className="pr-note">Šajā datu kopijā gada pārskati nav pieejami.</p>
      </section>
    );
  const previous = previousComparable(selected, series);
  return (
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
          {series.slice(0, MAX_YEARS).map((r) => (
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
  );
}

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
  const width = 200;
  const height = 44;
  const { zero, bars } = barGeometry(values, width, height);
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
