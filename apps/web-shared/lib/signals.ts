/**
 * "Signāli": a count of existing official flags for one company, each with its
 * source, date and the tab that shows the records. A count of sources with
 * records, not a weighted score or a verdict; no records means nothing is shown.
 */
import type { Financial, Profile } from "./types";
import { registerHighlights } from "./register-facts.ts";
import { listCounts, type SanctionsCounts } from "./sanctions.ts";
import { date, number, plural } from "./format.ts";

export type Signal = {
  key: string;
  text: string;
  /** Source name and date, e.g. "UR · 19.02.2008.". */
  source: string;
  /** Profile tab with the records. */
  topic: string;
};

type Row = Record<string, unknown>;
const rows = (data: Pick<Profile, "sections">, id: string): Row[] =>
  data.sections.find((s) => s.id === id)?.rows || [];
const day = (value: unknown) =>
  typeof value === "string" && /^\d{4}-\d{2}-\d{2}/.test(value)
    ? value.slice(0, 10)
    : "";
const newest = (values: unknown[]) => values.map(day).sort().at(-1) || "";

/** VID writes days as "02.01.2026"; text that is not a day gives "". */
const vidDay = (value: unknown) => {
  const [, d, m, y] = /^(\d{2})\.(\d{2})\.(\d{4})/.exec(String(value)) ?? [];
  return y ? `${y}-${m}-${d}` : "";
};

/** VID bans on trading in force on `today`: started, and neither ended nor lifted. */
const suspensionsInForce = (data: Pick<Profile, "sections">, today: string) =>
  rows(data, "pdb_saimndarbibaaptureta_odata").filter((row) => {
    const {
      Aizliegts_veikt_darijumus_no: from,
      Aizliegts_veikt_darijumus_lidz: until,
      Lemuma_par_atjaunosanu_datums: lifted,
    } = row;
    return (
      from &&
      vidDay(from) <= today &&
      !(until && vidDay(until) < today) &&
      !(lifted && vidDay(lifted) <= today)
    );
  });

const PROCEEDINGS: Record<string, string> = {
  INSOLVENCY: "Maksātnespējas process",
  LEGAL_PROTECTION: "Tiesiskās aizsardzības process",
  OUT_OF_COURT_LEGAL_PROTECTION: "Ārpustiesas tiesiskās aizsardzības process",
};

export function companySignals(
  data: Pick<Profile, "sections" | "rating" | "register_facts">,
  report: Financial | undefined,
  sanctions: { counts: SanctionsCounts; lists: string } | null,
  today = new Date().toISOString().slice(0, 10),
): Signal[] {
  const signals: Signal[] = [];

  const proceedings = rows(data, "insolvency_legal_person_proceeding");
  if (proceedings.length) {
    const form = new Set(proceedings.map((p) => String(p.proceeding_form)));
    const open = proceedings.filter((p) => !p.proceeding_ended_on).length;
    const latest = newest(proceedings.map((p) => p.proceeding_started_on));
    signals.push({
      key: "proceedings",
      text: `${form.size === 1 ? PROCEEDINGS[[...form][0]] || "Process tiesā" : "Process tiesā"}: ${number(proceedings.length)} ${plural(proceedings.length, "ieraksts", "ieraksti")}${open ? `, ${number(open)} bez beigu datuma` : ""}`,
      source: `UR${latest ? ` · jaunākais sākts ${date(latest)}` : ""}`,
      topic: "registry",
    });
  }

  const liquidations = rows(data, "liquidations");
  if (liquidations.length) {
    const latest = newest(liquidations.map((l) => l.date_from));
    signals.push({
      key: "liquidation",
      text: `Likvidācija: ${number(liquidations.length)} ${plural(liquidations.length, "ieraksts", "ieraksti")}`,
      source: `UR${latest ? ` · ${date(latest)}` : ""}`,
      topic: "registry",
    });
  }

  const [suspension] = suspensionsInForce(data, today);
  if (suspension)
    signals.push({
      key: "suspension",
      text: "VID apturējis saimniecisko darbību",
      source: `VID · no ${suspension.Aizliegts_veikt_darijumus_no}`,
      topic: "registry",
    });

  for (const flag of registerHighlights(data.register_facts)) {
    if (flag.family !== "min_wage" && flag.family !== "blacklist") continue;
    signals.push({
      key: flag.family,
      text:
        flag.family === "min_wage"
          ? "VID saraksts: vidējā alga minimālās algas apmērā vai mazāka"
          : flag.text,
      source: `${flag.family === "min_wage" ? "VID" : "PTAC"} · ${flag.period}`,
      topic: "records",
    });
  }

  if (sanctions) {
    const { counts } = sanctions,
      total = counts.identifier + counts.register_link + counts.name;
    if (total)
      signals.push({
        key: "sanctions",
        text: `Sankciju saraksti: ${listCounts(counts)}`,
        source: sanctions.lists,
        topic: "sanctions",
      });
  }

  if (report && typeof report.equity === "number" && report.equity < 0)
    signals.push({
      key: "equity",
      text: "Pašu kapitāls ir negatīvs",
      source: `UR gada pārskats · ${date(report.period_end)}`,
      topic: "reports",
    });

  if (data.rating?.value === "C")
    signals.push({
      key: "rating",
      text: `VID reitings C: ${(data.rating.description || "pārkāpumi saistību izpildē").toLowerCase()}`,
      source: `VID · ${data.rating.date || "datums nav norādīts"}`,
      topic: "tax",
    });

  return signals;
}
