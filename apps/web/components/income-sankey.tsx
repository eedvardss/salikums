"use client";
import { useMemo } from "react";
import type { Financial } from "@shared/lib/types";
import { money } from "@shared/lib/format";
import { incomeSankey, type IncomeFlow } from "@shared/lib/income-sankey";
import {
  BAR_WIDTH,
  HUB,
  INPUT_SIDE,
  OUTPUT_SIDE,
  SANKEY_HEIGHT,
  SANKEY_WIDTH,
  band,
  flowValueText,
  labelLines,
  sankeyLayout,
  type PlacedFlow,
} from "@shared/lib/income-sankey-layout";

const colors = {
  income: "#477baa",
  expense: "#89958f",
  profit: "#1b735c",
  loss: "#b65750",
  tax: "#aa8960",
  rounding: "#a9aeb8",
};

/** One year's income statement as flows: income on the left, costs and result on the right. */
export default function IncomeSankey({ report }: { report: Financial }) {
  const data = useMemo(() => incomeSankey(report), [report]);
  if (!data)
    return (
      <div className="income-sankey-empty">
        Šim pārskatam nav pietiekama savstarpēji saskaņojama datu sadalījuma.
        Pilnie dati ir sadaļā “Gada pārskati”.
      </div>
    );
  const { hubTop, hubHeight, shift, inputs, outputs } = sankeyLayout(data);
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
          viewBox={`0 0 ${SANKEY_WIDTH} ${SANKEY_HEIGHT}`}
          role="img"
          aria-label={`Ieņēmumu un izmaksu sadalījums ${report.year}. gadā. Rezultāts pēc nodokļa: ${money(data.profit, report.currency)}.`}
        >
          <g transform={`translate(${shift.toFixed(1)} 0)`}>
            <rect
              x={HUB.x}
              y={hubTop}
              width={HUB.width}
              height={hubHeight}
              rx="2"
              fill="#c8d3cd"
            />
            {inputs.map((flow) => (
              <FlowShape
                key={flow.key}
                flow={flow}
                side="input"
                currency={report.currency}
              />
            ))}
            {outputs.map((flow) => (
              <FlowShape
                key={flow.key}
                flow={flow}
                side="output"
                currency={report.currency}
              />
            ))}
          </g>
        </svg>
      </div>
      <span className="income-scroll-hint" aria-hidden="true">
        Ritini horizontāli ↔
      </span>
      <SankeyNotes report={report} data={data} />
    </div>
  );
}

/** A band between the hub and its outer bar, with the label beyond the bar. */
function FlowShape({
  flow,
  side,
  currency,
}: {
  flow: PlacedFlow;
  side: "input" | "output";
  currency: string;
}) {
  const isInput = side === "input";
  const { barX, labelX } = isInput ? INPUT_SIDE : OUTPUT_SIDE;
  const title = `${flow.label}: ${money(flow.value, currency)}`;
  return (
    <g tabIndex={0} aria-label={title} className="income-flow">
      <title>{title}</title>
      <path
        d={
          isInput
            ? band(barX + BAR_WIDTH, flow.y, HUB.x, flow.hubY, flow.height)
            : band(HUB.x + HUB.width, flow.hubY, barX, flow.y, flow.height)
        }
        fill={colors[flow.kind]}
        fillOpacity=".25"
      />
      <rect
        x={barX}
        y={flow.y}
        width={BAR_WIDTH}
        height={flow.height}
        fill={colors[flow.kind]}
        rx="1"
      />
      <text
        x={labelX}
        y={flow.y + flow.height / 2 - 4}
        textAnchor={isInput ? "end" : "start"}
        fill={flow.kind === "profit" ? colors.profit : "#3d4842"}
      >
        {labelLines(flow.label).map((line, i) =>
          i ? (
            <tspan key={i} x={labelX} dy="13">
              {line}
            </tspan>
          ) : (
            line
          ),
        )}
        <tspan x={labelX} dy="15" className="income-flow-value">
          {flowValueText(flow)}
        </tspan>
      </text>
    </g>
  );
}

/** "Par diagrammu": what the bands mean, and every flow in full, ungrouped. */
function SankeyNotes({
  report,
  data,
}: {
  report: Financial;
  data: IncomeFlow;
}) {
  const fullMoney = (value: number) => money(value, report.currency);
  return (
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
  );
}
