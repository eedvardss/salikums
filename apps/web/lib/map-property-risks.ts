export type RiskState = "signal" | "clear" | "nodata" | "unavailable" | "info";

export type RiskPart = {
  label: string;
  state: RiskState;
  value: string | null;
  date: string | null;
};
export type RiskSource = {
  name: string;
  url: string | null;
  licence: string | null;
  date: string | null;
};
export type RiskRow = {
  id: string;
  label: string;
  state: RiskState;
  parts: RiskPart[];
  sources: RiskSource[];
  note: string | null;
};
export type PropertyRisks = {
  rows: RiskRow[];
  summary: { signals: number; clear: number; nodata: number };
};

const STATES: RiskState[] = [
  "signal",
  "clear",
  "nodata",
  "unavailable",
  "info",
];

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw new Error("Invalid risk response");
  return value as Record<string, unknown>;
}
function text(value: unknown, max = 600) {
  return typeof value === "string" && value ? value.slice(0, max) : null;
}
function state(value: unknown): RiskState {
  if (!STATES.includes(value as RiskState))
    throw new Error("Invalid risk state");
  return value as RiskState;
}
function count(value: unknown) {
  if (typeof value !== "number" || !Number.isInteger(value) || value < 0)
    throw new Error("Invalid risk count");
  return value;
}

export function parsePropertyRisks(value: unknown): PropertyRisks {
  const body = object(value);
  const summary = object(body.summary);
  if (!Array.isArray(body.rows) || body.rows.length > 12)
    throw new Error("Invalid risk rows");
  return {
    summary: {
      signals: count(summary.signals),
      clear: count(summary.clear),
      nodata: count(summary.nodata),
    },
    rows: body.rows.map((raw) => {
      const row = object(raw);
      if (!Array.isArray(row.parts) || row.parts.length > 8)
        throw new Error("Invalid risk parts");
      return {
        id: text(row.id, 40) ?? "",
        label: text(row.label, 80) ?? "",
        state: state(row.state),
        note: text(row.note),
        parts: row.parts.map((item) => {
          const part = object(item);
          return {
            label: text(part.label, 120) ?? "",
            state: state(part.state),
            value: text(part.value),
            date: text(part.date, 32),
          };
        }),
        sources: (Array.isArray(row.sources) ? row.sources : [])
          .slice(0, 6)
          .map((item) => {
            const source = object(item);
            const url = text(source.url, 400);
            return {
              name: text(source.name, 160) ?? "",
              url: url && /^https:\/\//.test(url) ? url : null,
              licence: text(source.licence, 60),
              date: text(source.date, 32),
            };
          }),
      };
    }),
  };
}

/** "3 signāli · 4 bez atzīmēm", with unknown rows only when there are some. */
export function riskSummary({
  signals,
  clear,
  nodata,
}: PropertyRisks["summary"]) {
  // Latvian: …1 (not 11) takes the singular, 0 and …0/…11–19 the genitive plural.
  const signalWord =
    signals % 10 === 1 && signals % 100 !== 11
      ? "signāls"
      : signals % 10 === 0 || (signals % 100 >= 11 && signals % 100 <= 19)
        ? "signālu"
        : "signāli";
  return [
    `${signals} ${signalWord}`,
    `${clear} bez atzīmēm`,
    ...(nodata ? [`${nodata} bez datiem`] : []),
  ].join(" · ");
}

/** The wording the user sees for a row or part without a value of its own. */
export function stateText(state: RiskState) {
  return {
    signal: "signāls",
    clear: "nav konstatēts",
    nodata: "nav datu šai teritorijai",
    unavailable: "neizdevās ielādēt",
    info: "",
  }[state];
}
