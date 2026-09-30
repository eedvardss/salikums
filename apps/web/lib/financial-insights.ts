import type { Financial } from "./types";

export const INSIGHT_VERSION = 2;
const n = (v: number, digits = 1) =>
  new Intl.NumberFormat("lv-LV", { maximumFractionDigits: digits }).format(v);
const finite = (v: unknown): v is number =>
  typeof v === "number" && Number.isFinite(v);
const kind = (v: string) =>
  ({ UGP: "individual", UKGP: "consolidated" })[v] || v;
const quote = (name: string) => `“${name.replace(/["“”]/g, "")}”`;
const pct = (v: number) => `${n(Math.abs(v))}%`;
const amount = (v: number, currency: string) => `${n(v, 2)} ${currency}`;
const direction = (v: number) => (v > 0 ? "pieauga" : "samazinājās");
const scale = (r: Financial) =>
  ({ ONES: 1, THOUSANDS: 1000 })[String(r.raw?.metadata?.rounded_to_nearest)];
function validDate(value: string | null): value is string {
  return (
    !!value &&
    /^\d{4}-\d{2}-\d{2}$/.test(value) &&
    Number.isFinite(Date.parse(value)) &&
    new Date(value).toISOString().slice(0, 10) === value
  );
}
function eligible(r: Financial) {
  return (
    ["individual", "consolidated"].includes(kind(r.type)) &&
    /^[A-Z]{3}$/.test(r.currency) &&
    !!scale(r) &&
    validDate(r.period_start) &&
    validDate(r.period_end) &&
    r.period_end >= r.period_start
  );
}
export function comparable(a?: Financial, b?: Financial): boolean {
  return (
    !!a &&
    !!b &&
    eligible(a) &&
    eligible(b) &&
    kind(a.type) === kind(b.type) &&
    a.currency === b.currency &&
    a.period_start === b.period_start &&
    a.period_end === b.period_end
  );
}
function annual(r: Financial) {
  return (
    eligible(r) &&
    (Date.parse(r.period_end!) - Date.parse(r.period_start!)) / 86400000 >=
      364 &&
    (Date.parse(r.period_end!) - Date.parse(r.period_start!)) / 86400000 <= 365
  );
}
function previous(current: Financial, reports: Financial[]) {
  if (!annual(current)) return undefined;
  return selectReport(
    reports.filter(
      (r) =>
        annual(r) &&
        r.currency === current.currency &&
        r.period_start!.slice(5) === current.period_start!.slice(5) &&
        r.period_end!.slice(5) === current.period_end!.slice(5) &&
        Number(r.period_start!.slice(0, 4)) ===
          Number(current.period_start!.slice(0, 4)) - 1 &&
        Number(r.period_end!.slice(0, 4)) ===
          Number(current.period_end!.slice(0, 4)) - 1,
    ),
    kind(current.type),
    current.year - 1,
  );
}
export function selectReport(
  reports: Financial[],
  reportKind: string,
  year?: number,
  currency?: string,
) {
  return reports
    .filter(
      (r) =>
        kind(r.type) === kind(reportKind) &&
        (year == null || r.year === year) &&
        (!currency || r.currency === currency),
    )
    .sort(
      (a, b) =>
        String(b.period_end).localeCompare(String(a.period_end)) ||
        String(b.raw?.metadata?.created_at || "").localeCompare(
          String(a.raw?.metadata?.created_at || ""),
        ) ||
        b.id.localeCompare(a.id, undefined, { numeric: true }),
    )[0];
}
export function latestComparable(
  a: Financial[],
  b: Financial[],
  reportKind: string,
  currency: string,
) {
  const years = [...new Set(a.map((r) => r.year))].sort((x, y) => y - x);
  for (const year of years) {
    const left = selectReport(a, reportKind, year, currency),
      right = selectReport(b, reportKind, year, currency);
    if (comparable(left, right)) return [left!, right!] as const;
  }
  return undefined;
}
export type InsightSource = { company: string; report: Financial };
export type Insight = {
  id: string;
  text: string;
  calculations: string[];
  sources: InsightSource[];
};
export type InsightSubject = {
  name: string;
  registrationNumber: string;
  reports: Financial[];
  report?: Financial;
};
const source = (s: InsightSubject, r: Financial): InsightSource => ({
  company: s.name,
  report: r,
});
// Require a baseline above source rounding precision; never divide by a loss or zero.
const growth = (v: unknown, base: unknown, precision: number) =>
  finite(v) && finite(base) && v >= 0 && base > precision * 10
    ? (v / base - 1) * 100
    : null;
const meaningful = (v: number | null): v is number =>
  v !== null && Number.isFinite(v) && Math.abs(v) >= 0.1;
const valueEvidence = (
  s: InsightSubject,
  r: Financial,
  label: string,
  value: number,
) => `${s.name}, ${r.year}: ${label} ${amount(value, r.currency)}`;

function adjustment(s: InsightSubject): Insight | undefined {
  const r = s.report;
  if (
    !r ||
    !eligible(r) ||
    !finite(r.extraordinary_dividends) ||
    r.extraordinary_dividends <= 0 ||
    !finite(r.profit)
  )
    return;
  return {
    id: `dividends-${s.registrationNumber}`,
    text: `Uzņēmuma ${quote(s.name)} pārskatā norādīti ${amount(r.extraordinary_dividends, r.currency)} ārkārtas dividendēs; pārskata gada ${r.profit < 0 ? "zaudējumi" : "peļņa"} ir ${amount(Math.abs(r.profit), r.currency)}.`,
    calculations: [
      valueEvidence(s, r, "ārkārtas dividendes", r.extraordinary_dividends),
      valueEvidence(s, r, "pārskata gada peļņa vai zaudējumi", r.profit),
      "Peļņa pēc nodokļiem un pārskata gada rezultāts ir atsevišķi avota posteņi. Starp tiem var būt arī citi koriģējumi.",
    ],
    sources: [source(s, r)],
  };
}
function trend(s: InsightSubject): Insight | undefined {
  const r = s.report;
  if (!r) return;
  const p = previous(r, s.reports);
  if (!p) return;
  const sources = [source(s, p), source(s, r)],
    precision = Math.max(scale(r)!, scale(p)!);
  const a = p.profit_after_tax,
    b = r.profit_after_tax;
  if (finite(a) && finite(b) && ((a < 0 && b > 0) || (a > 0 && b < 0))) {
    return {
      id: `transition-${s.registrationNumber}`,
      text: `Uzņēmums ${quote(s.name)} ${r.year}. gadā ${b > 0 ? "pārgāja no zaudējumiem uz peļņu pēc nodokļiem" : "pārgāja no peļņas uz zaudējumiem pēc nodokļiem"}: ${amount(a, r.currency)} → ${amount(b, r.currency)}.`,
      calculations: [
        `${p.year}: ${amount(a, r.currency)}; ${r.year}: ${amount(b, r.currency)}. Procentu izmaiņa pārejai pāri nullei netiek aprēķināta.`,
      ],
      sources,
    };
  }
  if (finite(a) && finite(b) && a < 0 && b < 0 && Math.abs(b - a) > precision)
    return {
      id: `loss-${s.registrationNumber}`,
      text: `Uzņēmuma ${quote(s.name)} zaudējumi pēc nodokļiem ${r.year}. gadā ${b > a ? "samazinājās" : "palielinājās"} no ${amount(-a, r.currency)} līdz ${amount(-b, r.currency)}.`,
      calculations: [
        `${p.year}: ${amount(a, r.currency)}; ${r.year}: ${amount(b, r.currency)}`,
      ],
      sources,
    };
  const rev = growth(r.turnover, p.turnover, precision),
    profit = growth(b, a, precision);
  const evidence: string[] = [];
  if (meaningful(rev))
    evidence.push(
      `Apgrozījums: (${n(r.turnover!, 2)} / ${n(p.turnover!, 2)} − 1) × 100 = ${n(rev)}%.`,
    );
  if (meaningful(profit))
    evidence.push(
      `Peļņa pēc nodokļiem: (${n(b!, 2)} / ${n(a!, 2)} − 1) × 100 = ${n(profit)}%.`,
    );
  if (!evidence.length) return;
  const revText = `apgrozījums ${direction(rev!)} par ${pct(rev!)}`;
  const profitText = `peļņa pēc nodokļiem ${direction(profit!)} par ${pct(profit!)}`;
  const contrast =
    meaningful(rev) &&
    meaningful(profit) &&
    Math.sign(rev) !== Math.sign(profit);
  return {
    id: `trend-${s.registrationNumber}`,
    text: `Uzņēmuma ${quote(s.name)} ${r.year}. gada ${meaningful(rev) ? revText : ""}${meaningful(rev) && meaningful(profit) ? (contrast ? ", bet " : " un ") : ""}${meaningful(profit) ? profitText : ""} salīdzinājumā ar ${p.year}. gadu.`,
    calculations: evidence,
    sources,
  };
}
export function financialInsights(
  left: InsightSubject,
  right?: InsightSubject,
): Insight[] {
  if (!left.report || !eligible(left.report)) return [];
  if (
    right &&
    (left.registrationNumber === right.registrationNumber ||
      !comparable(left.report, right.report))
  )
    return [];
  const candidates: Insight[] = [];
  if (right?.report) {
    const a = left.report,
      b = right.report;
    const precision = Math.max(scale(a)!, scale(b)!);
    // Anchor on the larger turnover so swapping columns cannot reverse the story.
    const high = (a.turnover ?? 0) >= (b.turnover ?? 0) ? left : right;
    const low = high === left ? right : left;
    const h = high.report!,
      l = low.report!;
    const revenue = growth(h.turnover, l.turnover, precision),
      profit = growth(h.profit_after_tax, l.profit_after_tax, precision);
    if (meaningful(revenue)) {
      const text = `${a.year}. gadā uzņēmuma ${quote(high.name)} apgrozījums bija par ${pct(revenue)} lielāks nekā uzņēmumam ${quote(low.name)}${meaningful(profit) ? `, bet peļņa pēc nodokļiem — par ${pct(profit)} ${profit > 0 ? "lielāka" : "mazāka"}` : ""}.`;
      const calculations = [
        `Apgrozījums: (${n(h.turnover!, 2)} / ${n(l.turnover!, 2)} − 1) × 100 = ${n(revenue)}%.`,
      ];
      if (meaningful(profit))
        calculations.push(
          `Peļņa pēc nodokļiem: (${n(h.profit_after_tax!, 2)} / ${n(l.profit_after_tax!, 2)} − 1) × 100 = ${n(profit)}%.`,
        );
      candidates.push({
        id: "comparison",
        text,
        calculations,
        sources: [source(high, h), source(low, l)],
      });
    }
    if (
      finite(a.profit_after_tax) &&
      finite(b.profit_after_tax) &&
      finite(a.turnover) &&
      finite(b.turnover) &&
      a.turnover > precision * 10 &&
      b.turnover > precision * 10
    ) {
      const x = (a.profit_after_tax / a.turnover) * 100,
        y = (b.profit_after_tax / b.turnover) * 100;
      if (Number.isFinite(x) && Number.isFinite(y) && Math.abs(x - y) >= 0.1)
        candidates.push({
          id: "margin",
          text: `Peļņas pēc nodokļiem attiecība pret apgrozījumu: ${quote(left.name)} — ${n(x)}%, ${quote(right.name)} — ${n(y)}%. Atšķirība ir ${n(Math.abs(x - y))} procentpunkti.`,
          calculations: [
            `${left.name}: ${n(a.profit_after_tax, 2)} / ${n(a.turnover, 2)} × 100 = ${n(x)}%.`,
            `${right.name}: ${n(b.profit_after_tax, 2)} / ${n(b.turnover, 2)} × 100 = ${n(y)}%.`,
          ],
          sources: [source(left, a), source(right, b)],
        });
    }
  }
  const subjects = right ? [left, right] : [left];
  const adjustments = subjects.map(adjustment).filter((v): v is Insight => !!v);
  const trends = subjects.map(trend).filter((v): v is Insight => !!v);
  // Adjustments always remain visible; cap the entire block at three observations.
  return [...candidates, ...trends]
    .slice(0, Math.max(0, 3 - adjustments.length))
    .concat(adjustments);
}
export function companyInsightName(company: {
  name: string;
  raw?: Record<string, unknown>;
}) {
  return typeof company.raw?.name_in_quotes === "string" &&
    company.raw.name_in_quotes.trim()
    ? company.raw.name_in_quotes
    : company.name;
}

export type ComparisonConclusion = {
  title: string;
  explanation: string;
  winner: string | null;
  measures: {
    label: string;
    values: [number | null, number | null];
    unit: "percent" | "money";
  }[];
  evidence: Insight;
};
// These are display/materiality tolerances, not statistical significance tests.
export function comparisonConclusion(
  left: InsightSubject,
  right: InsightSubject,
): ComparisonConclusion | null {
  const a = left.report,
    b = right.report;
  if (
    !a ||
    !b ||
    left.registrationNumber === right.registrationNumber ||
    !comparable(a, b)
  )
    return null;
  const subjects = [left, right],
    reports = [a, b],
    priors = subjects.map((s) => previous(s.report!, s.reports));
  const margins = reports
    .map((r) =>
      finite(r.profit_after_tax) &&
      finite(r.turnover) &&
      r.turnover > scale(r)! * 10
        ? (r.profit_after_tax / r.turnover) * 100
        : null,
    )
    .map((v) => (finite(v) ? v : null)) as [number | null, number | null];
  const rates = reports
    .map((r, i) =>
      priors[i]
        ? growth(
            r.turnover,
            priors[i]!.turnover,
            Math.max(scale(r)!, scale(priors[i]!)!),
          )
        : null,
    )
    .map((v) => (finite(v) ? v : null)) as [number | null, number | null];
  // Bound each ratio using half a source rounding unit on both inputs.
  const ratioError = (
    numerator: number | null,
    denominator: number | null,
    numeratorScale: number,
    denominatorScale: number,
  ) => {
    if (
      !finite(numerator) ||
      !finite(denominator) ||
      denominator <= denominatorScale / 2
    )
      return 0;
    const central = (numerator / denominator) * 100;
    return Math.max(
      ...[-1, 1].flatMap((n) =>
        [-1, 1].map((d) =>
          Math.abs(
            ((numerator + (n * numeratorScale) / 2) /
              (denominator + (d * denominatorScale) / 2)) *
              100 -
              central,
          ),
        ),
      ),
    );
  };
  const marginTolerance = Math.max(
    0.1,
    reports.reduce(
      (sum, r) =>
        sum + ratioError(r.profit_after_tax, r.turnover, scale(r)!, scale(r)!),
      0,
    ),
  );
  const growthTolerance = Math.max(
    1,
    reports.reduce((sum, r, i) => {
      const p = priors[i];
      return (
        sum + (p ? ratioError(r.turnover, p.turnover, scale(r)!, scale(p)!) : 0)
      );
    }, 0),
  );
  const leader = (values: [number | null, number | null], tolerance: number) =>
    values.every(finite)
      ? Math.abs(values[0]! - values[1]!) < tolerance
        ? -1
        : values[0]! > values[1]!
          ? 0
          : 1
      : null;
  const m = leader(margins, marginTolerance),
    g = leader(rates, growthTolerance);
  let winner: string | null = null,
    title = "Rādītāji nesniedz viennozīmīgu pārsvaru.";
  let explanation = "Peļņas marža un apgrozījuma izaugsme ir līdzīga.";
  if (m !== null && g !== null && m >= 0 && m === g) {
    const winnerIndex = m === 0 ? 0 : 1;
    const s = subjects[winnerIndex];
    winner = s.registrationNumber;
    if (margins[winnerIndex]! > 0 && rates[winnerIndex]! >= 0) {
      title = `Kopumā ${quote(s.name)} ir priekšā rentabilitātē un izaugsmē.`;
      explanation =
        "Augstāka peļņas marža un straujāks apgrozījuma pieaugums salīdzinājumā ar otru uzņēmumu.";
    } else {
      title = `${quote(s.name)} salīdzinātie rādītāji ir labāki, taču ${margins[winnerIndex]! <= 0 ? "uzņēmums nestrādā ar peļņu" : "apgrozījums sarūk"}.`;
      explanation =
        "Secinājums balstīts uz peļņas maržu un apgrozījuma gada izmaiņu; augstāka vērtība nenozīmē pozitīvu rezultātu.";
    }
  } else if (m !== null && g !== null && m >= 0 && g >= 0) {
    title = `Rentabilitātē priekšā ${quote(subjects[m].name)}, izaugsmē — ${quote(subjects[g].name)}.`;
    explanation =
      "Vienota līdera nav: augstāka peļņas marža un labāka apgrozījuma gada izmaiņa ir dažādiem uzņēmumiem.";
  } else if (m !== null && m >= 0) {
    title = `${quote(subjects[m].name)} ir augstāka peļņas marža.`;
    explanation =
      g === null
        ? "Izaugsmes salīdzinājumam trūkst atbilstošu iepriekšējā gada datu."
        : "Apgrozījuma gada izmaiņa ir līdzīga; pārsvars ir rentabilitātē.";
  } else if (g !== null && g >= 0) {
    title = `${quote(subjects[g].name)} ir labāka apgrozījuma gada izmaiņa.`;
    explanation =
      m === null
        ? "Peļņas maržas salīdzinājumam trūkst datu."
        : "Peļņas marža ir līdzīga; pārsvars ir apgrozījuma izmaiņā.";
  } else if (m === null || g === null) {
    title = "Kopējam secinājumam nepietiek salīdzināmu datu.";
    explanation =
      "Pieejamās vērtības var apskatīt tabulā; trūkstošie dati netiek aizstāti ar nulli.";
  }
  const calculations = [
    `Vērtēti divi rādītāji: peļņa pēc nodokļiem / apgrozījums × 100 un (apgrozījums / iepriekšējā gada apgrozījums − 1) × 100.`,
    `Pārsvars tiek norādīts no ${n(marginTolerance, 2)} procentpunktu starpības maržā un ${n(growthTolerance, 2)} procentpunktu starpības izaugsmē. Tie ir attēlošanas sliekšņi, ņemot vērā avota noapaļojumu, nevis statistiskās nozīmības testi.`,
    "Kopējais secinājums attiecas tikai uz šiem diviem rādītājiem. Uzņēmuma lielums netiek uzskatīts par priekšrocību; maksātspēja, riski un nākotnes rezultāti nav vērtēti.",
    ...subjects.flatMap((s, i) => [
      `${s.name}: peļņas marža ${margins[i] === null ? "nav aprēķināma" : `${n(reports[i].profit_after_tax!, 2)} / ${n(reports[i].turnover!, 2)} × 100 = ${n(margins[i]!)}%`}.`,
      `${s.name}: apgrozījuma izmaiņa ${rates[i] === null ? "nav aprēķināma" : `(${n(reports[i].turnover!, 2)} / ${n(priors[i]!.turnover!, 2)} − 1) × 100 = ${n(rates[i]!)}%`}.`,
    ]),
  ];
  return {
    title,
    explanation,
    winner,
    measures: [
      { label: "Peļņas marža", values: margins, unit: "percent" },
      { label: "Apgrozījuma izmaiņa", values: rates, unit: "percent" },
      {
        label: "Peļņa pēc nodokļiem",
        values: [
          finite(a.profit_after_tax) ? a.profit_after_tax : null,
          finite(b.profit_after_tax) ? b.profit_after_tax : null,
        ],
        unit: "money",
      },
    ],
    evidence: {
      id: "conclusion",
      text: title,
      calculations,
      sources: subjects.flatMap((s, i) => [
        source(s, reports[i]),
        ...(priors[i] ? [source(s, priors[i]!)] : []),
      ]),
    },
  };
}
