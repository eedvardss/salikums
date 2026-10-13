"use client";
import { useMemo } from "react";
import type { Financial } from "@/lib/types";
import { compactNumber, money } from "@/lib/format";
import { incomeSankey, type Flow } from "../lib/income-sankey";

const colors = {
  income: "#477baa",
  expense: "#89958f",
  profit: "#1b735c",
  loss: "#b65750",
  tax: "#aa8960",
  rounding: "#a9aeb8",
};
function grouped(flows: Flow[]): Flow[] {
  const result = flows.filter((f) => f.kind === "profit" || f.kind === "loss");
  const keep = flows
    .filter((f) => !result.includes(f))
    .filter((f, i) => i < 2 || f.kind === "tax");
  const rest = flows.filter((f) => !keep.includes(f) && !result.includes(f));
  const extra: Flow[] =
    rest.length > 1
      ? [
          {
            key: "group",
            label: "Pārējās pozīcijas",
            value: rest.reduce((n, f) => n + f.value, 0),
            kind: rest[0].kind,
          },
        ]
      : rest;
  return [...keep, ...extra, ...result];
}
export default function IncomeSankey({ report }: { report: Financial }) {
  const data = useMemo(() => incomeSankey(report), [report]);
  if (!data)
    return (
      <div className="income-sankey-empty">
        Šim pārskatam nav pietiekama savstarpēji saskaņojama datu sadalījuma.
        Pilnie dati ir sadaļā “Gada pārskati”.
      </div>
    );
  const left = grouped(data.inputs),
    right = grouped(data.outputs);
  const height = 300,
    gap = 6;
  // Preserve proportional widths while reserving readable space for tiny flows.
  let low = 0,
    high = height / data.total;
  for (let i = 0; i < 40; i++) {
    const candidate = (low + high) / 2;
    const fits = [left, right].every(
      (flows) =>
        flows.reduce((n, f) => n + Math.max(36, f.value * candidate), 0) +
          gap * (flows.length - 1) <=
        height - 24,
    );
    if (fits) low = candidate;
    else high = candidate;
  }
  const scale = low;
  const hubHeight = data.total * scale,
    hubTop = (height - hubHeight) / 2;
  function positions(flows: Flow[]) {
    const sizes = flows.map((f) => Math.max(36, f.value * scale));
    const whole = sizes.reduce((n, h) => n + h, 0) + gap * (flows.length - 1);
    let y = (height - whole) / 2,
      offset = 0;
    return flows.map((f, i) => {
      const h = f.value * scale;
      const item = { ...f, y: y + (sizes[i] - h) / 2, h, hub: hubTop + offset };
      y += sizes[i] + gap;
      offset += h;
      return item;
    });
  }
  function band(x1: number, y1: number, x2: number, y2: number, h: number) {
    const middle = (x1 + x2) / 2;
    return `M${x1},${y1} C${middle},${y1} ${middle},${y2} ${x2},${y2} L${x2},${y2 + h} C${middle},${y2 + h} ${middle},${y1 + h} ${x1},${y1 + h} Z`;
  }
  const fullMoney = (v: number) => money(v, report.currency);
  // Labels wrap onto a second line after about 22 characters.
  const lines = (label: string) => {
    if (label.length <= 22) return [label];
    const cut = label.lastIndexOf(" ", 22);
    return cut > 0 ? [label.slice(0, cut), label.slice(cut + 1)] : [label];
  };
  // Approximate label widths (11px text, 12px bold values) so the drawing,
  // labels included, can be centred in the 810-unit frame.
  const labelWidth = (f: Flow) =>
    Math.max(
      ...lines(f.label).map((line) => line.length * 6.1),
      compactNumber(f.value, [2, 1, 2]).length * 7.2,
    );
  const leftEdge = 194 - Math.max(0, ...left.map(labelWidth));
  const rightEdge = 614 + Math.max(0, ...right.map(labelWidth));
  const shift = Math.max(
    4 - leftEdge,
    Math.min(806 - rightEdge, (810 - (rightEdge - leftEdge)) / 2 - leftEdge),
  );
  return (
    <div className="income-sankey">
      <div className="centrs-chart-caption">
        <span>Ieņēmumi → izmaksas un peļņa</span>
      </div>
      <div
        className="income-sankey-scroll"
        tabIndex={0}
        aria-label="Sankey diagramma; šaurā ekrānā ritini horizontāli"
      >
        <svg
          viewBox={`0 0 810 ${height}`}
          role="img"
          aria-label={`Ieņēmumu un izmaksu sadalījums ${report.year}. gadā. Rezultāts pēc nodokļa: ${fullMoney(data.profit)}.`}
        >
          <g transform={`translate(${shift.toFixed(1)} 0)`}>
            <rect
              x="398"
              y={hubTop}
              width="7"
              height={hubHeight}
              rx="2"
              fill="#c8d3cd"
            />
            {[
              { flows: positions(left), input: true },
              { flows: positions(right), input: false },
            ].map(({ flows, input }) =>
              flows.map((f) => {
                const x = input ? 204 : 598,
                  textX = input ? 194 : 614;
                const title = `${f.label}: ${fullMoney(f.value)}`;
                return (
                  <g
                    key={`${input}-${f.key}`}
                    tabIndex={0}
                    aria-label={title}
                    className="income-flow"
                  >
                    <title>{title}</title>
                    <path
                      d={
                        input
                          ? band(x + 7, f.y, 398, f.hub, f.h)
                          : band(405, f.hub, x, f.y, f.h)
                      }
                      fill={colors[f.kind]}
                      fillOpacity=".25"
                    />
                    <rect
                      x={x}
                      y={f.y}
                      width="7"
                      height={f.h}
                      fill={colors[f.kind]}
                      rx="1"
                    />
                    <text
                      x={textX}
                      y={f.y + f.h / 2 - 4}
                      textAnchor={input ? "end" : "start"}
                      fill={f.kind === "profit" ? colors.profit : "#3d4842"}
                    >
                      {lines(f.label).map((line, i) =>
                        i ? (
                          <tspan key={i} x={textX} dy="13">
                            {line}
                          </tspan>
                        ) : (
                          line
                        ),
                      )}
                      <tspan x={textX} dy="15" className="income-flow-value">
                        {compactNumber(f.value, [2, 1, 2])}
                      </tspan>
                    </text>
                  </g>
                );
              }),
            )}
          </g>
        </svg>
      </div>
      <span className="income-scroll-hint" aria-hidden="true">
        Ritini horizontāli ↔
      </span>
      <details className="income-flow-details">
        <summary>Par diagrammu</summary>
        <p>
          Joslu platums atbilst pārskata summām. Attēlots peļņas vai zaudējumu
          aprēķins, nevis naudas plūsma. Zaudējumi kreisajā pusē parāda izmaksu
          pārsniegumu pār ieņēmumiem.
        </p>
        <p>
          Rezultāts pēc nodokļa: {fullMoney(data.profit)}.
          {report.profit != null && Math.abs(report.profit - data.profit) > 1
            ? ` Pārskata gada rezultāts ir ${fullMoney(report.profit)}; turpmākās rezultāta korekcijas šajā diagrammā nav iekļautas.`
            : ""}
        </p>
        {data.rounding !== 0 && (
          <p>Noapaļošanas starpība: {fullMoney(Math.abs(data.rounding))}.</p>
        )}
        <div className="income-flow-tables">
          {[data.inputs, data.outputs].map((flows, i) => (
            <table key={i}>
              <caption>
                {i ? "Izmaksas un rezultāts" : "Ieņēmumi un korekcijas"}
              </caption>
              <tbody>
                {flows.map((f) => (
                  <tr key={f.key}>
                    <th scope="row">{f.label}</th>
                    <td>{fullMoney(f.value)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ))}
        </div>
      </details>
    </div>
  );
}
