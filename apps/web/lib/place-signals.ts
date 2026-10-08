/** Pure rules for turning point checks into a short, honest read-out. No network access. */

export type Fact = { label: string; value: string };
export type CheckStatus = "found" | "clear" | "outside" | "unavailable";
export type CheckGroup =
  "Plānojums" | "Vide un riski" | "Daba un mežs" | "Būvniecība" | "Darījumi";
export type CheckItem = {
  id: string;
  title: string;
  facts: Fact[];
  url?: string;
  classificationUrl?: string;
};
export type Check = {
  id: string;
  group: CheckGroup;
  label: string;
  status: CheckStatus;
  /** One line, safe to show without opening the check. */
  summary: string;
  items: CheckItem[];
  limited?: boolean;
  /** 0 = informative, 1 = worth knowing, 2 = needs attention, 3 = strong caution. */
  severity: 0 | 1 | 2 | 3;
  source: { name: string; url?: string };
  /** Honest limit of what this source can say. */
  caveat?: string;
};
export type Signal = {
  id: string;
  level: "attention" | "note";
  title: string;
  detail: string;
  checkId: string;
};

export const GROUP_ORDER: CheckGroup[] = [
  "Plānojums",
  "Vide un riski",
  "Daba un mežs",
  "Būvniecība",
  "Darījumi",
];

/** Mean metres per degree at Latvian latitudes, good enough for a search box. */
export function bboxAround(lng: number, lat: number, metres: number) {
  const dLat = metres / 111_320;
  const dLng = metres / (111_320 * Math.cos((lat * Math.PI) / 180));
  return [lng - dLng, lat - dLat, lng + dLng, lat + dLat]
    .map((value) => value.toFixed(6))
    .join(",");
}

/**
 * Strategic noise categories arrive as codes such as "Lden5054", "Lnight4044" or "Lden75"
 * (lower and upper bound in dB), or as plain ranges like "70-75".
 */
export function parseNoiseCategory(
  category: string,
): { lower: number; upper: number | null; label: string } | null {
  const text = category.replace(",", ".");
  const range = text.match(/(\d{2})\s*[-–]\s*(\d{2})/);
  if (range) {
    const [lower, upper] = [Number(range[1]), Number(range[2])];
    return { lower, upper, label: `${lower}–${upper} dB` };
  }
  const digits = text.replace(/\D/g, "");
  if (digits.length >= 4) {
    const lower = Number(digits.slice(0, 2));
    const upper = Number(digits.slice(2, 4));
    return { lower, upper, label: `${lower}–${upper} dB` };
  }
  if (digits.length === 2) {
    const lower = Number(digits);
    return { lower, upper: null, label: `${lower}+ dB` };
  }
  return null;
}

export function noiseLowerBound(category: string): number | null {
  return parseNoiseCategory(category)?.lower ?? null;
}

export function noiseSeverity(
  kind: "day" | "night",
  category: string,
): 0 | 1 | 2 {
  const lower = noiseLowerBound(category);
  if (lower == null) return 1;
  // Day: 55 dB WHO guideline; night: 45 dB. Two levels above is worth flagging.
  const limit = kind === "night" ? 45 : 55;
  return lower >= limit + 10 ? 2 : lower >= limit ? 1 : 0;
}

export function formatDate(value: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value);
  return match ? `${match[3]}.${match[2]}.${match[1]}.` : value;
}

export type Transaction = { id: string; date: string; amount: number | null };

export function parseTransactions(features: unknown): Transaction[] {
  if (!Array.isArray(features)) return [];
  const seen = new Set<string>();
  const result: Transaction[] = [];
  for (const feature of features) {
    const p = (feature as { properties?: Record<string, unknown> } | null)
      ?.properties;
    if (!p || p.cluster || p.aggregate) continue;
    const id = String(p.transactionId ?? p.id ?? "");
    if (!id || seen.has(id)) continue;
    seen.add(id);
    const amount = Number(p.transactionAmount);
    result.push({
      id,
      date: typeof p.transactionDate === "string" ? p.transactionDate : "",
      amount: Number.isFinite(amount) && amount > 0 ? amount : null,
    });
  }
  return result.sort((a, b) => b.date.localeCompare(a.date));
}

export function summariseTransactions(items: Transaction[]): string {
  if (!items.length) return "Ēkā reģistrētu darījumu nav";
  const latest = items[0];
  const money = latest.amount
    ? `${new Intl.NumberFormat("lv-LV").format(latest.amount)} €`
    : "summa nav norādīta";
  return `${items.length} ${items.length === 1 ? "darījums" : "darījumi"} · jaunākais ${formatDate(latest.date)} · ${money}`;
}

const LEVEL_WORD: Record<number, string> = {
  1: "Vērts zināt",
  2: "Jāpārbauda",
  3: "Svarīgi",
};

/** The few things a person should read first: found, non-trivial checks, strongest first. */
export function buildSignals(checks: Check[], limit = 4): Signal[] {
  return checks
    .filter((check) => check.status === "found" && check.severity >= 1)
    .sort(
      (a, b) =>
        b.severity - a.severity ||
        GROUP_ORDER.indexOf(a.group) - GROUP_ORDER.indexOf(b.group),
    )
    .slice(0, limit)
    .map((check) => ({
      id: `signal-${check.id}`,
      level: check.severity >= 2 ? "attention" : "note",
      title: check.summary || check.label,
      detail: `${LEVEL_WORD[check.severity]} · ${check.label}`,
      checkId: check.id,
    }));
}

export function coverage(checks: Check[]) {
  const answered = checks.filter(
    (check) => check.status === "found" || check.status === "clear",
  ).length;
  return {
    total: checks.length,
    answered,
    outside: checks.filter((check) => check.status === "outside").length,
    unavailable: checks.filter((check) => check.status === "unavailable")
      .length,
    found: checks.filter((check) => check.status === "found").length,
  };
}

/** "Dzirnavu iela 105B, Rīga, LV-1011" -> "Rīga, Dzirnavu iela 105B", the form the company search matches. */
export function companyLocationQuery(label: string): string {
  const parts = label
    .split(",")
    .map((part) => part.trim())
    .filter((part) => part && !/^LV-\d+$/i.test(part));
  if (!parts.length) return "";
  return parts.length > 1 ? `${parts[1]}, ${parts[0]}` : parts[0];
}

export type CompanyRow = {
  status?: string;
  turnover?: number | null;
  employees?: number | null;
};

export function summariseCompanies(total: number, rows: CompanyRow[]) {
  const active = rows.filter((row) => row.status === "active");
  const sum = (values: (number | null | undefined)[]) => {
    const present = values.filter(
      (value): value is number => typeof value === "number" && value >= 0,
    );
    return present.length ? present.reduce((a, b) => a + b, 0) : null;
  };
  return {
    total,
    active: active.length,
    complete: rows.length >= total,
    employees: sum(active.map((row) => row.employees)),
    turnover: sum(active.map((row) => row.turnover)),
  };
}
