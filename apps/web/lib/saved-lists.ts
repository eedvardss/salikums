/**
 * Saved company lists: named lists kept only in this browser's localStorage.
 * A list stores company identifiers, the name at the time of saving, when it
 * was added and the visitor's optional private note. Figures are never stored:
 * the /saved page loads them live from the current data snapshot.
 */
import { registrationNumber } from "./screening.ts";

export type SavedCompany = {
  id: string;
  name: string;
  addedAt: number;
  note: string;
};
export type SavedList = {
  id: string;
  name: string;
  createdAt: number;
  companies: SavedCompany[];
};

/** Versioned, so a future format can ignore (and replace) older data. */
export const savedListsKey = "salikums:saved-lists:v1";
export const savedListsLimit = 20;
/** The batch-screening request that loads live data takes up to 50 companies. */
export const savedListSize = 50;
export const savedNoteLimit = 500;
export const savedListNameLimit = 80;

const companyIdPattern = /^[0-9A-Za-z-]{1,32}$/;
const listIdPattern = /^[0-9A-Za-z-]{1,40}$/;
const nameLimit = 300;

const positiveTime = (value: unknown): value is number =>
  typeof value === "number" && Number.isFinite(value) && value > 0;

/** Collapses whitespace and trims to `limit` characters. */
function clean(value: string, limit: number) {
  return value.replace(/\s+/g, " ").trim().slice(0, limit);
}

/** Notes keep their line breaks; only the ends are trimmed. */
function cleanNote(value: string) {
  return value
    .replace(/\r\n?/g, "\n")
    .replace(/[ \t]+\n/g, "\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim()
    .slice(0, savedNoteLimit);
}

function company(value: unknown): SavedCompany | null {
  if (!value || typeof value !== "object") return null;
  const { id, name, addedAt, note } = value as Record<string, unknown>;
  if (typeof id !== "string" || !companyIdPattern.test(id)) return null;
  if (typeof name !== "string" || !name.trim()) return null;
  if (!positiveTime(addedAt)) return null;
  return {
    id,
    name: clean(name, nameLimit),
    addedAt,
    note: typeof note === "string" ? cleanNote(note) : "",
  };
}

function list(value: unknown): SavedList | null {
  if (!value || typeof value !== "object") return null;
  const { id, name, createdAt, companies } = value as Record<string, unknown>;
  if (typeof id !== "string" || !listIdPattern.test(id)) return null;
  if (typeof name !== "string" || !clean(name, savedListNameLimit)) return null;
  if (!positiveTime(createdAt) || !Array.isArray(companies)) return null;
  const seen = new Set<string>();
  return {
    id,
    name: clean(name, savedListNameLimit),
    createdAt,
    companies: companies
      .map(company)
      .filter(
        (item): item is SavedCompany =>
          !!item && !seen.has(item.id) && !!seen.add(item.id),
      )
      .slice(0, savedListSize),
  };
}

/** Reads stored JSON defensively: anything unexpected is dropped, never thrown. */
export function parseSavedLists(raw: string | null): SavedList[] {
  if (!raw) return [];
  let stored: unknown;
  try {
    stored = JSON.parse(raw);
  } catch {
    return [];
  }
  const lists = (stored as { lists?: unknown } | null)?.lists;
  if (!Array.isArray(lists)) return [];
  const seen = new Set<string>();
  return lists
    .map(list)
    .filter(
      (item): item is SavedList =>
        !!item && !seen.has(item.id) && !!seen.add(item.id),
    )
    .slice(0, savedListsLimit);
}

export function serializeSavedLists(lists: SavedList[]): string {
  return JSON.stringify({ lists: lists.slice(0, savedListsLimit) });
}

/** A random list identifier; it never carries the list's name or notes. */
export function newListId(): string {
  try {
    if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID();
  } catch {
    // Insecure contexts have no randomUUID; fall through.
  }
  return `l${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`;
}

/** "Mans saraksts", then "Saraksts 2", "Saraksts 3"… whichever is free. */
export function defaultListName(lists: SavedList[]) {
  const names = new Set(lists.map((item) => item.name.toLowerCase()));
  if (!names.has("mans saraksts")) return "Mans saraksts";
  for (let index = 2; ; index++)
    if (!names.has(`saraksts ${index}`)) return `Saraksts ${index}`;
}

export type ListChange =
  | { ok: true; lists: SavedList[] }
  | { ok: false; reason: "lists_full" | "list_full" | "missing" | "invalid" };

export function createList(
  lists: SavedList[],
  name: string,
  now: number,
  id = newListId(),
): ListChange {
  if (lists.length >= savedListsLimit)
    return { ok: false, reason: "lists_full" };
  const entry = list({
    id,
    name: clean(name, savedListNameLimit) || defaultListName(lists),
    createdAt: now,
    companies: [],
  });
  if (!entry || lists.some((item) => item.id === entry.id))
    return { ok: false, reason: "invalid" };
  return { ok: true, lists: [...lists, entry] };
}

function update(
  lists: SavedList[],
  listId: string,
  change: (item: SavedList) => SavedList | ListChange,
): ListChange {
  const index = lists.findIndex((item) => item.id === listId);
  if (index < 0) return { ok: false, reason: "missing" };
  const next = change(lists[index]);
  if ("ok" in next) return next;
  return {
    ok: true,
    lists: lists.map((item, position) => (position === index ? next : item)),
  };
}

export function renameList(lists: SavedList[], listId: string, name: string) {
  const value = clean(name, savedListNameLimit);
  if (!value) return { ok: false, reason: "invalid" } as ListChange;
  return update(lists, listId, (item) => ({ ...item, name: value }));
}

export function deleteList(lists: SavedList[], listId: string): ListChange {
  if (!lists.some((item) => item.id === listId))
    return { ok: false, reason: "missing" };
  return { ok: true, lists: lists.filter((item) => item.id !== listId) };
}

/**
 * Adds companies to the end of a list in the given order. Companies already in
 * the list keep their place, time and note (an empty incoming note never
 * erases one). Refused as a whole when the list would exceed its size.
 */
export function addCompanies(
  lists: SavedList[],
  listId: string,
  companies: { id: string; name: string; note?: string; addedAt?: number }[],
  now: number,
): ListChange {
  return update(lists, listId, (item) => {
    const known = new Map(item.companies.map((entry) => [entry.id, entry]));
    const added: SavedCompany[] = [];
    for (const incoming of companies) {
      const entry = company({
        id: incoming.id.trim(),
        name: incoming.name,
        addedAt: positiveTime(incoming.addedAt) ? incoming.addedAt : now,
        note: incoming.note ?? "",
      });
      if (!entry) continue;
      const existing = known.get(entry.id);
      if (existing) {
        if (!existing.note && entry.note)
          known.set(entry.id, { ...existing, note: entry.note });
        continue;
      }
      known.set(entry.id, entry);
      added.push(entry);
    }
    if (item.companies.length + added.length > savedListSize)
      return { ok: false, reason: "list_full" };
    return {
      ...item,
      companies: [
        ...item.companies.map((entry) => known.get(entry.id) ?? entry),
        ...added,
      ],
    };
  });
}

export function removeCompany(
  lists: SavedList[],
  listId: string,
  companyId: string,
) {
  return update(lists, listId, (item) => ({
    ...item,
    companies: item.companies.filter((entry) => entry.id !== companyId),
  }));
}

export function setNote(
  lists: SavedList[],
  listId: string,
  companyId: string,
  note: string,
): ListChange {
  return update(lists, listId, (item) =>
    item.companies.some((entry) => entry.id === companyId)
      ? {
          ...item,
          companies: item.companies.map((entry) =>
            entry.id === companyId
              ? { ...entry, note: cleanNote(note) }
              : entry,
          ),
        }
      : { ok: false, reason: "missing" },
  );
}

/** Ids of the lists that hold the company. */
export function listsWith(lists: SavedList[], companyId: string) {
  return lists
    .filter((item) => item.companies.some((entry) => entry.id === companyId))
    .map((item) => item.id);
}

export function changeMessage(
  reason: Exclude<ListChange, { ok: true }>["reason"],
) {
  return reason === "lists_full"
    ? `Var saglabāt līdz ${savedListsLimit} sarakstiem. Izdzēs kādu sarakstu, lai izveidotu jaunu.`
    : reason === "list_full"
      ? `Sarakstā var būt līdz ${savedListSize} uzņēmumiem.`
      : reason === "missing"
        ? "Saraksts vairs nav atrodams — iespējams, tas dzēsts citā cilnē."
        : "Ievadi saraksta nosaukumu.";
}

// ── CSV: the export adds the list's own columns; the same file imports back ──

/** RFC 4180 rows (quoted fields may hold separators and line breaks). */
export function parseCsv(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = "";
  let quoted = false;
  const source = text.replace(/^﻿/, "");
  for (let index = 0; index < source.length; index++) {
    const char = source[index];
    if (quoted) {
      if (char === '"' && source[index + 1] === '"') {
        cell += '"';
        index += 1;
      } else if (char === '"') quoted = false;
      else cell += char;
    } else if (char === '"' && cell === "") quoted = true;
    else if (char === ",") {
      row.push(cell);
      cell = "";
    } else if (char === "\n" || char === "\r") {
      if (char === "\r" && source[index + 1] === "\n") index += 1;
      row.push(cell);
      rows.push(row);
      row = [];
      cell = "";
    } else cell += char;
  }
  if (cell !== "" || row.length) {
    row.push(cell);
    rows.push(row);
  }
  return rows;
}

/** Same rule as the API's CSV: a leading formula character gets an apostrophe. */
export function csvText(value: string) {
  return /^[=+\-@\t\r]/.test(value) ? `'${value}` : value;
}

function csvField(value: string) {
  return /[",\r\n]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value;
}

export function toCsv(rows: string[][]) {
  return rows.map((row) => row.map(csvField).join(",")).join("\r\n") + "\r\n";
}

const isoDay = (time: number) => {
  const day = new Date(time);
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${day.getFullYear()}-${pad(day.getMonth() + 1)}-${pad(day.getDate())}`;
};

export const savedColumns = ["saved_list", "saved_on", "note"] as const;

/**
 * The batch-screening CSV with the list's columns appended to every row:
 * list name, the day the company was added and (optionally) the private note.
 * Rows are matched on `input`, which is the saved registration number.
 */
export function withSavedColumns(
  csv: string,
  item: SavedList,
  includeNotes: boolean,
) {
  const rows = parseCsv(csv).filter((row) => row.some((cell) => cell !== ""));
  if (!rows.length) return "﻿" + toCsv([[...savedColumns]]);
  const header = rows[0];
  const input = header.indexOf("input");
  const saved = new Map(item.companies.map((entry) => [entry.id, entry]));
  const columns = includeNotes ? savedColumns : savedColumns.slice(0, 2);
  return (
    "﻿" +
    toCsv([
      [...header, ...columns],
      ...rows.slice(1).map((row) => {
        const entry = saved.get(row[input] ?? "");
        const values = [
          csvText(item.name),
          entry ? isoDay(entry.addedAt) : "",
          entry ? csvText(entry.note) : "",
        ];
        return [...row, ...values.slice(0, columns.length)];
      }),
    ])
  );
}

/** "saraksts-buvnieki-2025-dati-2026-10-01.csv": ASCII only, safe characters. */
export function exportFilename(
  name: string,
  year: number | null,
  snapshot: string | null,
) {
  const slug =
    name
      .normalize("NFKD")
      .replace(/\p{M}/gu, "")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 40) || "saraksts";
  const day = /^\d{4}-\d{2}-\d{2}/.test(snapshot ?? "")
    ? snapshot!.slice(0, 10)
    : "";
  return `saraksts-${slug}${year ? `-${year}` : ""}${day ? `-dati-${day}` : ""}.csv`;
}

export type ImportedCompany = {
  id: string;
  name: string | null;
  note: string;
  addedAt: number | null;
};

/**
 * Companies in an exported list file (or any CSV/text with registration
 * numbers), in file order without repeats. Our own export is read by column;
 * other files contribute the registration numbers they contain.
 */
export function importedCompanies(text: string): ImportedCompany[] {
  const rows = parseCsv(text);
  const header = rows[0]?.map((cell) => cell.trim().toLowerCase()) ?? [];
  const column = (name: string) => header.indexOf(name);
  const number = column("registration_number");
  const found: ImportedCompany[] = [];
  const seen = new Set<string>();
  const push = (entry: ImportedCompany) => {
    if (seen.has(entry.id)) return;
    seen.add(entry.id);
    found.push(entry);
  };
  const unquote = (value: string) => value.replace(/^'(?=[=+\-@\t\r])/, "");
  if (number >= 0) {
    const input = column("input");
    const name = column("name");
    const note = column("note");
    const savedOn = column("saved_on");
    for (const row of rows.slice(1)) {
      const id =
        registrationNumber(row[number] ?? "") ??
        (input >= 0 ? registrationNumber(row[input] ?? "") : null);
      if (!id) continue;
      const day =
        savedOn >= 0
          ? /^(\d{4})-(\d{2})-(\d{2})$/.exec(row[savedOn] ?? "")
          : null;
      const addedAt = day
        ? new Date(
            Number(day[1]),
            Number(day[2]) - 1,
            Number(day[3]),
            12,
          ).getTime()
        : null;
      push({
        id,
        name: name >= 0 && row[name]?.trim() ? unquote(row[name].trim()) : null,
        note: note >= 0 ? unquote(row[note] ?? "") : "",
        addedAt: addedAt && Number.isFinite(addedAt) ? addedAt : null,
      });
    }
    return found;
  }
  for (const match of text.matchAll(/(?<![\d])(?:LV)?(\d{11}|\d{9})(?![\d])/gi))
    push({ id: match[1], name: null, note: "", addedAt: null });
  return found;
}

/** The list name in an exported file's `saved_list` column, or "". */
export function importedListName(text: string) {
  const [header, ...rows] = parseCsv(text);
  const column = header?.map((cell) => cell.trim()).indexOf("saved_list") ?? -1;
  if (column < 0) return "";
  const value = rows.find((row) => row[column]?.trim())?.[column] ?? "";
  return clean(value.replace(/^'(?=[=+\-@\t\r])/, ""), savedListNameLimit);
}

/** Tab-separated "number ⇥ name" lines: pastes into spreadsheets and /screening. */
export function listText(item: SavedList, names: Map<string, string>) {
  return item.companies
    .map((entry) => `${entry.id}\t${names.get(entry.id) ?? entry.name}`)
    .join("\n");
}
