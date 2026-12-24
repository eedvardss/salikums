/** Geometry of the income Sankey: which flows are drawn, where, and how wide. */
import { compactNumber } from "./format.ts";
import type { Flow, IncomeFlow } from "./income-sankey.ts";

export type PlacedFlow = Flow & {
  /** Top of the flow at its outer edge. */
  y: number;
  /** Top of the flow at the central bar. */
  hubY: number;
  height: number;
};

export const SANKEY_WIDTH = 810;
export const SANKEY_HEIGHT = 300;
/** The central bar that income flows into and costs and profit flow out of. */
export const HUB = { x: 398, width: 7 };
/** The outer bar of each side and the anchor of its labels. */
export const INPUT_SIDE = { barX: 204, labelX: 194 };
export const OUTPUT_SIDE = { barX: 598, labelX: 614 };
export const BAR_WIDTH = 7;

const GAP = 6;
/** Room for a flow's label and value, however thin the flow itself is. */
const MIN_SLOT = 36;
const VERTICAL_MARGIN = 24;
const LABEL_LINE_LENGTH = 22;
const EDGE_MARGIN = 4;

const sum = (values: number[]) => values.reduce((total, v) => total + v, 0);
const slotHeights = (flows: Flow[], scale: number) =>
  flows.map((f) => Math.max(MIN_SLOT, f.value * scale));
const stackHeight = (slots: number[]) => sum(slots) + GAP * (slots.length - 1);

/** The two largest flows, taxes and the result; the rest become one flow. */
function groupSmallFlows(flows: Flow[]): Flow[] {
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
            value: sum(rest.map((f) => f.value)),
            kind: rest[0].kind,
          },
        ]
      : rest;
  return [...keep, ...extra, ...result];
}

/** The largest height per euro at which both sides fit, by bisection. Preserves
 * proportional widths while reserving readable space for tiny flows. */
function fittingScale(total: number, sides: Flow[][]) {
  let low = 0;
  let high = SANKEY_HEIGHT / total;
  for (let i = 0; i < 40; i++) {
    const candidate = (low + high) / 2;
    const fits = sides.every(
      (flows) =>
        stackHeight(slotHeights(flows, candidate)) <=
        SANKEY_HEIGHT - VERTICAL_MARGIN,
    );
    if (fits) low = candidate;
    else high = candidate;
  }
  return low;
}

/** Stacks one side's flows around the middle, joined without gaps at the hub. */
function placeFlows(flows: Flow[], scale: number, hubTop: number) {
  const slots = slotHeights(flows, scale);
  let slotTop = (SANKEY_HEIGHT - stackHeight(slots)) / 2;
  let hubOffset = 0;
  return flows.map((flow, i): PlacedFlow => {
    const height = flow.value * scale;
    const placed = {
      ...flow,
      y: slotTop + (slots[i] - height) / 2,
      hubY: hubTop + hubOffset,
      height,
    };
    slotTop += slots[i] + GAP;
    hubOffset += height;
    return placed;
  });
}

/** Labels wrap onto a second line after about 22 characters. */
export function labelLines(label: string) {
  if (label.length <= LABEL_LINE_LENGTH) return [label];
  const cut = label.lastIndexOf(" ", LABEL_LINE_LENGTH);
  return cut > 0 ? [label.slice(0, cut), label.slice(cut + 1)] : [label];
}

export const flowValueText = (flow: Flow) =>
  compactNumber(flow.value, [2, 1, 2]);

/** Approximate width of a flow's label: 11px text, 12px bold value. */
const labelWidth = (flow: Flow) =>
  Math.max(
    ...labelLines(flow.label).map((line) => line.length * 6.1),
    flowValueText(flow).length * 7.2,
  );

/** How far to move the drawing so that, labels included, it is centred in the frame. */
function centringShift(inputs: Flow[], outputs: Flow[]) {
  const left = INPUT_SIDE.labelX - Math.max(0, ...inputs.map(labelWidth));
  const right = OUTPUT_SIDE.labelX + Math.max(0, ...outputs.map(labelWidth));
  return Math.max(
    EDGE_MARGIN - left,
    Math.min(
      SANKEY_WIDTH - EDGE_MARGIN - right,
      (SANKEY_WIDTH - (right - left)) / 2 - left,
    ),
  );
}

export function sankeyLayout(income: IncomeFlow) {
  const inputs = groupSmallFlows(income.inputs);
  const outputs = groupSmallFlows(income.outputs);
  const scale = fittingScale(income.total, [inputs, outputs]);
  const hubHeight = income.total * scale;
  const hubTop = (SANKEY_HEIGHT - hubHeight) / 2;
  return {
    hubTop,
    hubHeight,
    shift: centringShift(inputs, outputs),
    inputs: placeFlows(inputs, scale, hubTop),
    outputs: placeFlows(outputs, scale, hubTop),
  };
}

/** The outline of a curved band between two edges of equal height. */
export function band(
  x1: number,
  y1: number,
  x2: number,
  y2: number,
  height: number,
) {
  const middle = (x1 + x2) / 2;
  return `M${x1},${y1} C${middle},${y1} ${middle},${y2} ${x2},${y2} L${x2},${y2 + height} C${middle},${y2 + height} ${middle},${y1 + height} ${x1},${y1 + height} Z`;
}
