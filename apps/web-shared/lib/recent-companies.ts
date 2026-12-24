/**
 * Recently viewed companies: a small, device-local list kept in localStorage.
 * Only companies are recorded (never people), and only what is needed to show
 * the list without a request: registration number, name and last-view time.
 */
export type RecentCompany = { id: string; name: string; viewedAt: number };

/** Versioned, so a future format can ignore (and replace) older data. */
export const recentCompaniesKey = "salikums:recent-companies:v1";
/** "off" when the visitor chose not to keep the history on this device. */
export const recentCompaniesOffKey = "salikums:recent-companies:off";
export const recentCompaniesLimit = 10;

const idPattern = /^[0-9A-Za-z-]{1,32}$/;
const nameLimit = 300;

function valid(value: unknown): value is RecentCompany {
  if (!value || typeof value !== "object") return false;
  const { id, name, viewedAt } = value as Record<string, unknown>;
  return (
    typeof id === "string" &&
    idPattern.test(id) &&
    typeof name === "string" &&
    name.trim().length > 0 &&
    typeof viewedAt === "number" &&
    Number.isFinite(viewedAt) &&
    viewedAt > 0
  );
}

/** Newest first, one entry per company, at most `recentCompaniesLimit`. */
function normalise(items: RecentCompany[]): RecentCompany[] {
  const seen = new Set<string>();
  return [...items]
    .sort((a, b) => b.viewedAt - a.viewedAt)
    .filter((item) => !seen.has(item.id) && seen.add(item.id))
    .slice(0, recentCompaniesLimit);
}

/** Reads stored JSON defensively: anything unexpected becomes an empty list. */
export function parseRecentCompanies(raw: string | null): RecentCompany[] {
  if (!raw) return [];
  let stored: unknown;
  try {
    stored = JSON.parse(raw);
  } catch {
    return [];
  }
  if (!stored || typeof stored !== "object") return [];
  const items = (stored as { items?: unknown }).items;
  if (!Array.isArray(items)) return [];
  return normalise(
    items.filter(valid).map(({ id, name, viewedAt }) => ({
      id,
      name: name.trim().slice(0, nameLimit),
      viewedAt,
    })),
  );
}

export function serializeRecentCompanies(items: RecentCompany[]): string {
  return JSON.stringify({ items: normalise(items) });
}

/** Moves (or adds) the company to the top with a fresh view time. */
export function addRecentCompany(
  items: RecentCompany[],
  company: { id: string; name: string },
  now: number,
): RecentCompany[] {
  const entry = {
    id: company.id.trim(),
    name: company.name.trim().slice(0, nameLimit),
    viewedAt: now,
  };
  if (!valid(entry)) return normalise(items);
  return normalise([entry, ...items.filter((item) => item.id !== entry.id)]);
}

const pad = (value: number) => String(value).padStart(2, "0");

/** Short Latvian last-view label: "tikko", "pirms 5 min", "šodien 14:05", "vakar 09:12", "12.09.2026.". */
export function recentViewLabel(viewedAt: number, now: number): string {
  const viewed = new Date(viewedAt);
  const elapsed = now - viewedAt;
  if (elapsed < 60_000) return "tikko";
  if (elapsed < 3_600_000) return `pirms ${Math.floor(elapsed / 60_000)} min`;
  const time = `${pad(viewed.getHours())}:${pad(viewed.getMinutes())}`;
  const today = new Date(now);
  today.setHours(0, 0, 0, 0);
  const day = new Date(viewed);
  day.setHours(0, 0, 0, 0);
  // Calendar days, so a DST change does not shift "vakar".
  const days = Math.round((today.getTime() - day.getTime()) / 86_400_000);
  if (days <= 0) return `šodien ${time}`;
  if (days === 1) return `vakar ${time}`;
  return `${pad(viewed.getDate())}.${pad(viewed.getMonth() + 1)}.${viewed.getFullYear()}.`;
}
