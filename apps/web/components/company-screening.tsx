"use client";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  ArrowLeftRight,
  ArrowRight,
  Bookmark,
  ChevronDown,
  Download,
  FileUp,
  LoaderCircle,
  Search,
} from "lucide-react";
import BrowseHeader from "./browse-header";
import Select from "./select";
import { saveBlob } from "./discovery-export";
import { SaveDialog, type SaveRequest } from "./save-company";
import { useCompanySuggestions } from "./use-company-suggestions";
import { date, money, number, statusLabel } from "@/lib/format";
import { attachmentName } from "@/lib/discovery-export";
import { comparisonUrl } from "@/lib/comparison";
import {
  type ScreeningCandidate,
  type ScreeningCompany,
  type ScreeningItem,
  type ScreeningResult,
  compareTargets,
  companiesLabel,
  countsSummary,
  entryBlock,
  invalidReason,
  parseEntries,
  recordDetails,
  resolutionLabels,
  officialDetails,
  stateAidDetails,
  sanctionDetails,
  listMatchLine,
  screeningCounts,
  screeningFileLimit,
  screeningLimit,
  uniqueEntries,
  urlEntries,
  withRepeats,
} from "@/lib/screening";
import { checkedLists, listCounts } from "@/lib/sanctions";
import styles from "./company-screening.module.css";

type Options = { years: number[]; default_year: number | null };
type Status =
  | { kind: "idle"; message: string }
  | { kind: "loading"; message: string }
  | { kind: "error"; message: string };

const unknown = "nav datu";
const placeholder = "40003900008\nRimi Latvia\nLV40103900008\nTet, SIA";

async function failure(response: Response, fallback: string) {
  const body = await response.json().catch(() => null);
  const detail = (body as { detail?: unknown } | null)?.detail;
  return typeof detail === "string" && detail ? detail : fallback;
}

async function post(path: string, body: unknown, signal?: AbortSignal) {
  return fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
}

/** A missing value: a dash for the eye, the reason for tooltips and screen readers. */
function Missing({ title = unknown }: { title?: string }) {
  return (
    <span className={styles.missing} title={title}>
      <span aria-hidden="true">—</span>
      <span className="sr-only">{title}</span>
    </span>
  );
}

function Amount({ value }: { value: number | null | undefined }) {
  if (value == null) return <Missing />;
  return (
    <span data-negative={value < 0 || undefined}>
      {number(value, Number.isInteger(value) ? 0 : 2)}
    </span>
  );
}

function Financials({
  company,
  year,
}: {
  company: ScreeningCompany;
  year: number | null;
}) {
  const report = company.financial;
  if (!report) {
    const title = `${unknown}: nav ${year ?? "izvēlētā"}. gada individuālā gada pārskata EUR`;
    return (
      <>
        <td className={styles.number}>
          <Missing title={title} />
          {company.latest_report_year != null && (
            <small className={styles.hint}>
              jaunākais: {company.latest_report_year}
            </small>
          )}
        </td>
        <td className={styles.number}>
          <Missing title={title} />
        </td>
        <td className={styles.number}>
          <Missing title={title} />
        </td>
        <td className={styles.number}>
          <Missing title={title} />
        </td>
      </>
    );
  }
  return (
    <>
      <td className={styles.number}>
        <Amount value={report.turnover} />
      </td>
      <td className={styles.number}>
        <Amount value={report.profit_after_tax} />
      </td>
      <td className={styles.number}>
        <Amount value={report.employees} />
      </td>
      <td className={styles.number}>
        <Amount value={report.equity} />
      </td>
    </>
  );
}

function RegisterCell({ company }: { company: ScreeningCompany }) {
  if (!company.register_records.length)
    return <Missing title={`${unknown}: šajā UR datu kopijā ierakstu nav`} />;
  return (
    <ul className={styles.records}>
      {company.register_records.map((record) => (
        <li
          key={`${record.kind}:${record.label}`}
          data-open={record.open || undefined}
        >
          <span>{record.label}</span>
          <small>{recordDetails(record)}</small>
        </li>
      ))}
    </ul>
  );
}

function OfficialCell({
  company,
  checked,
}: {
  company: ScreeningCompany;
  checked: boolean;
}) {
  const records = company.official_records || [];
  if (!records.length)
    return (
      <Missing
        title={
          checked
            ? `${unknown}: pēdējā VID minimālās algas sarakstā un PTAC sarakstos ierakstu nav`
            : `${unknown}: VID un PTAC saraksti nav importēti`
        }
      />
    );
  return (
    <ul className={styles.records}>
      {records.map((record) => (
        <li key={record.family} data-open>
          <span>{record.label}</span>
          <small>{officialDetails(record)}</small>
        </li>
      ))}
    </ul>
  );
}

function StateAidCell({
  company,
  sourceDate,
}: {
  company: ScreeningCompany;
  sourceDate: string | null;
}) {
  const aid = company.state_aid;
  if (!aid)
    return (
      <Missing
        title={`${unknown}: Finanšu ministrijas de minimis reģistrā (${date(sourceDate)}) ierakstu nav`}
      />
    );
  return (
    <ul className={styles.records}>
      <li data-open>
        <span>{money(Math.round(aid.amount_eur))}</span>
        <small>{stateAidDetails(aid)}</small>
      </li>
    </ul>
  );
}

function SanctionsCell({
  company,
  sourceDate,
}: {
  company: ScreeningCompany;
  sourceDate: string | null;
}) {
  const copy = sourceDate
    ? `UR sankciju datu kopijā (faila datums ${date(sourceDate)})`
    : "UR sankciju datu kopijā";
  if (!company.sanctions.length)
    return (
      <span
        className={styles.noData}
        title={`${copy} ierakstu nav. Tas nav apliecinājums, ka uzņēmums nav sankciju sarakstos.`}
      >
        {unknown}
      </span>
    );
  const details = company.sanctions.map(sanctionDetails);
  return (
    <span className={styles.sanctions}>
      <strong>
        {company.sanctions.length}{" "}
        {company.sanctions.length === 1 ? "ieraksts" : "ieraksti"}
      </strong>
      {details.map((detail, index) => (
        <small key={index}>{detail}</small>
      ))}
    </span>
  );
}

function ListsCell({
  company,
  checked,
}: {
  company: ScreeningCompany;
  checked: string;
}) {
  const lists = company.sanctions_lists;
  if (!lists) return <Missing />;
  if (!lists.matches.length)
    return (
      <span
        className={styles.noData}
        title={`Pārbaudīts pret: ${checked}. Tas neapliecina, ka sankciju risku nav.`}
      >
        {listCounts(lists.counts)}
      </span>
    );
  return (
    <span className={styles.sanctions}>
      <Link href={`/company/${company.registration_number}?section=sanctions`}>
        <strong>{listCounts(lists.counts)}</strong>
      </Link>
      {[...new Set(lists.matches.map(listMatchLine))].map((line) => (
        <small key={line}>{line}</small>
      ))}
    </span>
  );
}

function CandidateButton({
  candidate,
  onChoose,
  busy,
}: {
  candidate: ScreeningCandidate;
  onChoose: (id: string) => void;
  busy: boolean;
}) {
  return (
    <li>
      <button
        type="button"
        className={styles.candidate}
        disabled={busy}
        onClick={() => onChoose(candidate.registration_number)}
        aria-label={`Izvēlēties ${candidate.legal_name || candidate.name}, ${candidate.registration_number}`}
      >
        <span>
          <strong>{candidate.legal_name || candidate.name}</strong>
          <small>
            {candidate.registration_number} · {statusLabel(candidate.status)}
            {candidate.address ? ` · ${candidate.address}` : ""}
          </small>
        </span>
        <ArrowRight size={15} aria-hidden="true" />
      </button>
    </li>
  );
}

function OtherCompany({
  onChoose,
  busy,
  autoOpen,
}: {
  onChoose: (id: string) => void;
  busy: boolean;
  autoOpen: boolean;
}) {
  const id = useId();
  const [open, setOpen] = useState(autoOpen);
  const [query, setQuery] = useState("");
  const suggestions = useCompanySuggestions(query, 5, open);
  if (!open)
    return (
      <button
        type="button"
        className="text-button"
        onClick={() => setOpen(true)}
      >
        Meklēt citu uzņēmumu
      </button>
    );
  return (
    <div className={styles.search}>
      <label htmlFor={id}>Meklēt uzņēmumu</label>
      <div className={styles.searchField}>
        <Search size={15} aria-hidden="true" />
        <input
          id={id}
          value={query}
          autoComplete="off"
          spellCheck={false}
          placeholder="Nosaukums vai reģistrācijas numurs"
          onChange={(event) => setQuery(event.target.value)}
        />
        {suggestions.loading && (
          <LoaderCircle size={15} className="spin" aria-hidden="true" />
        )}
      </div>
      <p className={styles.searchStatus} role="status">
        {suggestions.loading
          ? "Meklē…"
          : suggestions.failed
            ? "Meklēšana neizdevās."
            : suggestions.finished && !suggestions.items.length
              ? "Nekas nav atrasts."
              : ""}
      </p>
      {!!suggestions.items.length && (
        <ul className={styles.candidates}>
          {suggestions.items.map((company) => (
            <CandidateButton
              key={company.registration_number}
              candidate={{ ...company, legal_name: null, legal_form: null }}
              onChoose={onChoose}
              busy={busy}
            />
          ))}
        </ul>
      )}
    </div>
  );
}

function Chooser({
  item,
  onChoose,
  busy,
  error,
}: {
  item: ScreeningItem;
  onChoose: (id: string) => void;
  busy: boolean;
  error: string;
}) {
  const ambiguous = item.resolution === "ambiguous";
  const message =
    item.resolution === "invalid"
      ? invalidReason(item.reason)
      : ambiguous
        ? item.inactive_exact
          ? "Precīzi sakrīt tikai neaktīvs uzņēmums; ir arī aktīvi uzņēmumi ar līdzīgu nosaukumu. Izvēlies pareizo:"
          : item.form_mismatch
            ? "Precīzs nosaukums atrasts tikai ar citu uzņēmējdarbības formu. Izvēlies uzņēmumu:"
            : `Šādu nosaukumu ${item.candidate_total > item.candidates.length ? `ir vismaz ${number(item.candidate_total)} uzņēmumiem` : "ir vairākiem uzņēmumiem"}. Izvēlies pareizo:`
        : /^(?:LV)?[\d\s.-]+$/i.test(item.input)
          ? "Šāds reģistrācijas numurs datu kopijā nav atrasts."
          : item.candidates.length
            ? "Precīza nosaukuma nav. Līdzīgi nosaukumi (izvēlies, ja kāds ir pareizs):"
            : "Precīza vai līdzīga nosaukuma nav.";
  return (
    <div className={styles.chooser}>
      <p>{message}</p>
      {item.resolution !== "invalid" && (
        <>
          {!!item.candidates.length && (
            <ul className={styles.candidates}>
              {item.candidates.map((candidate) => (
                <CandidateButton
                  key={candidate.registration_number}
                  candidate={candidate}
                  onChoose={onChoose}
                  busy={busy}
                />
              ))}
            </ul>
          )}
          <OtherCompany
            onChoose={onChoose}
            busy={busy}
            autoOpen={!item.candidates.length}
          />
        </>
      )}
      {busy && (
        <p className={styles.rowStatus}>
          <LoaderCircle size={14} className="spin" aria-hidden="true" /> Ielādē
          izvēlēto uzņēmumu…
        </p>
      )}
      {error && (
        <p className={styles.rowError} role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

const columns = 14;

export default function CompanyScreening() {
  const params = useSearchParams();
  const textId = useId();
  const [text, setText] = useState(() => params.get("q") || "");
  const [year, setYear] = useState(() => params.get("year") || "");
  const [options, setOptions] = useState<Options | null>(null);
  const [result, setResult] = useState<ScreeningResult | null>(null);
  const [submitted, setSubmitted] = useState<string[]>([]);
  const [choices, setChoices] = useState<Record<string, string>>({});
  const [originals, setOriginals] = useState<Record<number, ScreeningItem>>({});
  const [status, setStatus] = useState<Status>({ kind: "idle", message: "" });
  const [rowBusy, setRowBusy] = useState<number | null>(null);
  const [rowErrors, setRowErrors] = useState<Record<number, string>>({});
  const [announcement, setAnnouncement] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [exporting, setExporting] = useState(false);
  const [exportMessage, setExportMessage] = useState("");
  const [saving, setSaving] = useState<SaveRequest | null>(null);
  const saveOpener = useRef<HTMLButtonElement>(null);
  const request = useRef<AbortController | null>(null);
  // After a choice or undo the clicked control is gone; focus moves to its row.
  const focusLine = useRef<number | null>(null);
  const entries = useMemo(() => uniqueEntries(parseEntries(text)), [text]);
  const block = entryBlock(entries.length);
  const items = result?.items ?? [];
  const counts = screeningCounts(items);
  const targets = compareTargets(selected);
  const sanctionsSource = result?.sources.sanctions?.observed_at ?? null;
  const stateAidDate =
    result?.state_aid_source?.source_modified_at ??
    result?.state_aid_source?.acquired_at ??
    null;
  const listsChecked = checkedLists(result?.sanctions_lists ?? []);

  useEffect(() => {
    fetch("/api/v1/discovery/options")
      .then((response) => (response.ok ? response.json() : null))
      .then((data: Options | null) => data && setOptions(data))
      .catch(() => {});
  }, []);
  useEffect(() => () => request.current?.abort(), []);
  useEffect(() => {
    if (focusLine.current === null) return;
    document.getElementById(`${textId}-row-${focusLine.current}`)?.focus();
    focusLine.current = null;
  }, [result, textId]);
  // A short list in the URL (shared link or reload) is checked once on arrival.
  // (No run-once guard: a development remount aborts the first request.)
  useEffect(() => {
    if (entries.length && !block) void check(entries, year, {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function writeUrl(list: string[], nextYear: string) {
    const next = new URLSearchParams();
    const short = urlEntries(list);
    if (short) next.set("q", short);
    if (nextYear) next.set("year", nextYear);
    const search = next.toString();
    window.history.replaceState(
      null,
      "",
      "/screening" + (search ? "?" + search : ""),
    );
  }

  async function check(
    list: string[],
    nextYear: string,
    nextChoices: Record<string, string>,
  ) {
    const reason = entryBlock(list.length);
    if (reason) {
      setStatus({ kind: "error", message: reason });
      return;
    }
    request.current?.abort();
    const abort = new AbortController();
    request.current = abort;
    setStatus({
      kind: "loading",
      message: `Pārbauda ${companiesLabel(list.length)}…`,
    });
    try {
      const response = await post(
        "/api/v1/screening",
        {
          lines: list,
          year: nextYear ? Number(nextYear) : null,
          choices: nextChoices,
        },
        abort.signal,
      );
      if (!response.ok)
        throw new Error(
          await failure(response, "Neizdevās pārbaudīt sarakstu."),
        );
      const data = (await response.json()) as ScreeningResult;
      if (abort.signal.aborted) return;
      setResult({ ...data, items: withRepeats(data.items) });
      setSubmitted(list);
      setChoices(nextChoices);
      setOriginals({});
      setRowErrors({});
      setSelected([]);
      setExportMessage("");
      writeUrl(list, nextYear);
      setStatus({
        kind: "idle",
        message: `Pārbaudīti ${companiesLabel(data.items.length)}: ${countsSummary(screeningCounts(data.items))}.`,
      });
    } catch (error) {
      if (abort.signal.aborted) return;
      setStatus({
        kind: "error",
        message:
          error instanceof Error && error.message
            ? error.message === "Failed to fetch"
              ? "Neizdevās sazināties ar serveri. Mēģini vēlreiz."
              : error.message
            : "Neizdevās pārbaudīt sarakstu.",
      });
    } finally {
      if (request.current === abort) request.current = null;
    }
  }

  async function choose(item: ScreeningItem, id: string) {
    if (!result) return;
    setRowBusy(item.line);
    setRowErrors((errors) => ({ ...errors, [item.line]: "" }));
    try {
      const response = await post("/api/v1/screening", {
        lines: [item.input],
        year: result.year,
        choices: { [item.input]: id },
      });
      if (!response.ok)
        throw new Error(
          await failure(response, "Neizdevās ielādēt izvēlēto uzņēmumu."),
        );
      const data = (await response.json()) as ScreeningResult;
      const chosen = data.items[0];
      if (!chosen?.company) throw new Error("Izvēlētais uzņēmums nav atrasts.");
      setOriginals((current) => ({
        ...current,
        [item.line]: current[item.line] ?? item,
      }));
      setChoices((current) => ({ ...current, [item.input]: id }));
      setResult((current) =>
        current
          ? {
              ...current,
              items: withRepeats(
                current.items.map((row) =>
                  row.line === item.line
                    ? {
                        ...chosen,
                        line: row.line,
                        occurrences: row.occurrences,
                      }
                    : row,
                ),
              ),
            }
          : current,
      );
      focusLine.current = item.line;
      setAnnouncement(`${item.line}. rindā izvēlēts ${chosen.company.name}.`);
      // The summary above the table now carries the updated counts.
      setStatus({ kind: "idle", message: "" });
    } catch (error) {
      setRowErrors((errors) => ({
        ...errors,
        [item.line]:
          error instanceof Error && error.message !== "Failed to fetch"
            ? error.message
            : "Neizdevās ielādēt izvēlēto uzņēmumu. Mēģini vēlreiz.",
      }));
    } finally {
      setRowBusy(null);
    }
  }

  function undo(item: ScreeningItem) {
    const original = originals[item.line];
    if (!original) return;
    setChoices(({ [item.input]: _removed, ...rest }) => rest);
    setOriginals(({ [item.line]: _restored, ...rest }) => rest);
    setSelected((ids) =>
      ids.filter((id) => id !== item.company?.registration_number),
    );
    setResult((current) =>
      current
        ? {
            ...current,
            items: withRepeats(
              current.items.map((row) =>
                row.line === item.line ? original : row,
              ),
            ),
          }
        : current,
    );
    focusLine.current = item.line;
    setAnnouncement(`${item.line}. rindā izvēle atcelta.`);
    setStatus({ kind: "idle", message: "" });
  }

  async function readFile(file: File) {
    if (file.size > screeningFileLimit) {
      setStatus({
        kind: "error",
        message: "Fails ir lielāks par 1 MB. Izvēlies mazāku sarakstu.",
      });
      return;
    }
    try {
      const list = uniqueEntries(parseEntries(await file.text(), true));
      setText(list.join("\n"));
      setStatus({
        kind: list.length > screeningLimit ? "error" : "idle",
        message: list.length
          ? `No faila nolasīti ${companiesLabel(list.length)}.${list.length > screeningLimit ? " " + entryBlock(list.length) : " Spied “Pārbaudīt”."}`
          : "Failā nav atrasts neviens ieraksts.",
      });
    } catch {
      setStatus({ kind: "error", message: "Neizdevās nolasīt failu." });
    }
  }

  async function exportCsv() {
    if (!result || exporting) return;
    setExporting(true);
    setExportMessage("Sagatavo CSV…");
    try {
      const response = await post("/api/v1/screening.csv", {
        lines: submitted,
        year: result.year,
        choices,
      });
      if (!response.ok)
        throw new Error(
          await failure(response, "Neizdevās sagatavot CSV. Mēģini vēlreiz."),
        );
      saveBlob(
        await response.blob(),
        attachmentName(
          response.headers.get("Content-Disposition"),
          "uznemumu-parbaude.csv",
        ),
      );
      setExportMessage(`CSV lejupielādēts: ${items.length} rindas.`);
    } catch (error) {
      setExportMessage(
        error instanceof Error && error.message !== "Failed to fetch"
          ? error.message
          : "Neizdevās sagatavot CSV. Mēģini vēlreiz.",
      );
    } finally {
      setExporting(false);
    }
  }

  function toggle(id: string) {
    setSelected((ids) =>
      ids.includes(id)
        ? ids.filter((value) => value !== id)
        : ids.length < 2
          ? [...ids, id]
          : ids,
    );
  }

  const shownYear = result?.year ?? (year ? Number(year) : null);
  const yearValue = year || String(result?.year ?? options?.default_year ?? "");
  return (
    <main id="main" className={`browse-page ${styles.page}`}>
      <BrowseHeader title="Uzņēmumu pārbaude">
        <Link href="/companies">Uzņēmumu atlase</Link>
        <Link href="/saved">Saglabātie saraksti</Link>
      </BrowseHeader>
      <SaveDialog
        request={saving}
        opener={saveOpener}
        onClose={() => setSaving(null)}
      />
      <form
        className={styles.form}
        onSubmit={(event) => {
          event.preventDefault();
          void check(entries, year, choices);
        }}
      >
        <label htmlFor={textId} className={styles.label}>
          Reģistrācijas numuri vai nosaukumi
        </label>
        <textarea
          id={textId}
          className={styles.textarea}
          value={text}
          rows={7}
          spellCheck={false}
          placeholder={placeholder}
          aria-describedby={`${textId}-hint ${textId}-count`}
          onChange={(event) => setText(event.target.value)}
        />
        <div className={styles.inputMeta}>
          <p id={`${textId}-hint`}>
            Viens uzņēmums rindā — vai saraksts, kas atdalīts ar komatiem,
            semikoliem vai tabulācijām (piemēram, kolonna no tabulas).
            Reģistrācijas numurs var būt ar LV prefiksu. Atkārtojumi tiek
            apvienoti.
          </p>
          <span
            id={`${textId}-count`}
            className={styles.count}
            data-over={entries.length > screeningLimit || undefined}
            aria-label={`${entries.length} no ${screeningLimit} uzņēmumiem`}
          >
            {entries.length} / {screeningLimit}
          </span>
        </div>
        <div className={styles.actions}>
          <button
            type="submit"
            className={styles.primary}
            aria-disabled={
              Boolean(block) || status.kind === "loading" || undefined
            }
            title={block || undefined}
          >
            {status.kind === "loading" ? (
              <LoaderCircle size={16} className="spin" aria-hidden="true" />
            ) : (
              <Search size={16} aria-hidden="true" />
            )}
            Pārbaudīt
          </button>
          <label className={styles.file}>
            <FileUp size={15} aria-hidden="true" />
            Augšupielādēt CSV vai TXT
            <input
              type="file"
              className="sr-only"
              accept=".csv,.txt,text/csv,text/plain"
              onChange={(event) => {
                const file = event.target.files?.[0];
                event.target.value = "";
                if (file) void readFile(file);
              }}
            />
          </label>
          {text && (
            <button
              type="button"
              className="text-button"
              onClick={() => {
                setText("");
                setStatus({ kind: "idle", message: "" });
              }}
            >
              Notīrīt
            </button>
          )}
        </div>
        <p
          className={styles.status}
          data-tone={status.kind === "error" ? "error" : undefined}
          role={status.kind === "error" ? "alert" : "status"}
        >
          {status.message}
        </p>
      </form>
      {result && (
        <section
          className={`browse-results ${styles.results}`}
          aria-busy={status.kind === "loading"}
          aria-labelledby={`${textId}-results`}
        >
          <div className={`browse-results-toolbar ${styles.toolbar}`}>
            <h2 id={`${textId}-results`} className={styles.summary}>
              {countsSummary(counts) || "Nav rezultātu"}
            </h2>
            <div className={styles.tools}>
              {options && (
                <Select
                  label="Pārskata gads"
                  showLabel
                  value={yearValue}
                  options={options.years.map((value) => ({
                    value: String(value),
                    label: String(value),
                  }))}
                  onValueChange={(value) => {
                    setYear(value);
                    void check(submitted, value, choices);
                  }}
                />
              )}
              <button
                type="button"
                className={styles.tool}
                onClick={exportCsv}
                aria-busy={exporting || undefined}
                aria-label="Lejupielādēt CSV — visas rindas, arī neatrastās"
                title="Visas rindas, arī neatrastās, ar pārbaudes statusu"
              >
                <Download size={15} aria-hidden="true" />
                <span className={styles.verb}>Lejupielādēt </span>CSV
              </button>
              <button
                ref={saveOpener}
                type="button"
                className={styles.tool}
                aria-haspopup="dialog"
                aria-disabled={!counts.resolved || undefined}
                title={
                  counts.resolved
                    ? "Saglabāt atrastos uzņēmumus sarakstā šajā pārlūkā"
                    : "Sarakstā nav atrastu uzņēmumu"
                }
                onClick={() => {
                  const found = items.flatMap((item) =>
                    item.company && !item.same_as_line
                      ? [
                          {
                            id: item.company.registration_number,
                            name: item.company.name,
                          },
                        ]
                      : [],
                  );
                  if (!found.length)
                    return setExportMessage(
                      "Sarakstā nav atrastu uzņēmumu, ko saglabāt.",
                    );
                  setSaving({
                    companies: found,
                    bulk: true,
                    label: `Pārbaudē atrasti ${companiesLabel(found.length)}`,
                  });
                }}
              >
                <Bookmark size={15} aria-hidden="true" />
                Saglabāt
              </button>
              {targets ? (
                <Link
                  className={styles.tool}
                  href={comparisonUrl(targets[0], targets[1])}
                >
                  <ArrowLeftRight size={15} aria-hidden="true" />
                  Salīdzināt
                </Link>
              ) : (
                <button
                  type="button"
                  className={styles.tool}
                  aria-disabled="true"
                  title="Atzīmē tabulā 2 uzņēmumus, lai tos salīdzinātu"
                  aria-label="Salīdzināt — atzīmē tabulā 2 uzņēmumus"
                  onClick={() =>
                    setExportMessage(
                      "Atzīmē tabulā 2 uzņēmumus, lai tos salīdzinātu.",
                    )
                  }
                >
                  <ArrowLeftRight size={15} aria-hidden="true" />
                  Salīdzināt{selected.length ? ` (${selected.length}/2)` : ""}
                </button>
              )}
            </div>
          </div>
          <p className={styles.toolMessage} role="status">
            {exportMessage}
          </p>
          <p className="sr-only" role="status">
            {announcement}
          </p>
          <div
            className={styles.scroller}
            tabIndex={0}
            role="region"
            aria-label="Pārbaudes rezultātu tabula"
          >
            <table className={styles.table}>
              <caption className="sr-only">
                Pārbaudes rezultāti · {shownYear ?? ""}. gada individuālie gada
                pārskati EUR, UR un VID reģistru dati
              </caption>
              <thead>
                <tr>
                  <th scope="col">Uzņēmums</th>
                  <th scope="col">Statuss</th>
                  <th scope="col">Nozare · teritorija</th>
                  <th scope="col" className={styles.number}>
                    Apgrozījums
                    <small>{shownYear} · EUR</small>
                  </th>
                  <th scope="col" className={styles.number}>
                    Peļņa pēc nodokļiem
                    <small>{shownYear} · EUR</small>
                  </th>
                  <th scope="col" className={styles.number}>
                    Darbinieki
                    <small>{shownYear} · pārskatā</small>
                  </th>
                  <th scope="col" className={styles.number}>
                    Pašu kapitāls
                    <small>{shownYear} · EUR</small>
                  </th>
                  <th scope="col">PVN</th>
                  <th scope="col">VID reitings</th>
                  <th scope="col">UR ieraksti</th>
                  <th scope="col">VID · PTAC</th>
                  {result?.checks.state_aid && (
                    <th scope="col">
                      De minimis atbalsts
                      {stateAidDate && (
                        <small>kopija {date(stateAidDate)}</small>
                      )}
                    </th>
                  )}
                  <th scope="col">
                    UR sankcijas
                    {sanctionsSource && (
                      <small>kopija {date(sanctionsSource)}</small>
                    )}
                  </th>
                  {result?.checks.sanctions_lists && (
                    <th scope="col" title={`Pārbaudīts pret: ${listsChecked}`}>
                      Sankciju saraksti
                      <small>
                        {number(result.sanctions_lists?.length ?? 0)} saraksti
                      </small>
                    </th>
                  )}
                  <th scope="col">
                    <span className="sr-only">Atzīmēt salīdzināšanai</span>
                    <ArrowLeftRight size={14} aria-hidden="true" />
                  </th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => {
                  const company = item.company;
                  if (!company)
                    return (
                      <tr key={item.line} data-state={item.resolution}>
                        {/* One full-width cell pinned to the visible area, so the
                            chooser stays readable however far the table scrolls. */}
                        <th
                          scope="row"
                          colSpan={columns}
                          className={styles.unresolved}
                          id={`${textId}-row-${item.line}`}
                          tabIndex={-1}
                        >
                          <div className={styles.unresolvedBody}>
                            <div className={styles.unresolvedInput}>
                              <span className={styles.line}>{item.line}</span>
                              <span className={styles.input}>{item.input}</span>
                              <span className={styles.state}>
                                {resolutionLabels[item.resolution]}
                                {item.occurrences > 1
                                  ? ` · ${item.occurrences}× sarakstā`
                                  : ""}
                              </span>
                            </div>
                            <Chooser
                              item={item}
                              busy={rowBusy === item.line}
                              error={rowErrors[item.line] || ""}
                              onChoose={(id) => void choose(item, id)}
                            />
                          </div>
                        </th>
                      </tr>
                    );
                  const id = company.registration_number;
                  const comparable = /^\d{11}$/.test(id);
                  return (
                    <tr key={item.line} data-state={item.resolution}>
                      <th
                        scope="row"
                        className={styles.identity}
                        id={`${textId}-row-${item.line}`}
                        tabIndex={-1}
                      >
                        <span className={styles.line}>{item.line}</span>
                        <Link className={styles.name} href={`/company/${id}`}>
                          {company.name}
                        </Link>
                        <span className={styles.meta}>
                          {id}
                          {company.legal_form ? ` · ${company.legal_form}` : ""}
                        </span>
                        <span className={styles.state}>
                          {resolutionLabels[item.resolution]}
                          {item.input !== id ? ` · “${item.input}”` : ""}
                          {item.occurrences > 1
                            ? ` · ${item.occurrences}× sarakstā`
                            : ""}
                        </span>
                        {item.same_as_line && (
                          <span className={styles.note}>
                            Tas pats uzņēmums kā {item.same_as_line}. rindā
                          </span>
                        )}
                        {originals[item.line] && (
                          <button
                            type="button"
                            className="text-button"
                            onClick={() => undo(item)}
                          >
                            Mainīt izvēli
                          </button>
                        )}
                      </th>
                      <td>
                        <span
                          className={styles.badge}
                          data-status={company.status}
                        >
                          {statusLabel(company.status)}
                        </span>
                        <small className={styles.hint}>
                          {company.registered_on
                            ? `reģ. ${date(company.registered_on)}`
                            : ""}
                          {company.terminated_on
                            ? ` · izslēgts ${date(company.terminated_on)}`
                            : ""}
                        </small>
                      </td>
                      <td>
                        {company.industry ? (
                          <span title={`VID ${company.industry_year ?? ""}`}>
                            NACE {company.industry}
                          </span>
                        ) : (
                          <Missing title={`${unknown}: VID NACE kods nav`} />
                        )}
                        {company.municipality && (
                          <small className={styles.hint}>
                            {company.municipality}
                          </small>
                        )}
                      </td>
                      <Financials company={company} year={result.year} />
                      <td>
                        {company.vat ? (
                          <>
                            {company.vat.active ? "Maksātājs" : "Izslēgts"}
                            <small className={styles.hint}>
                              {company.vat.active
                                ? company.vat.registered_on
                                  ? `kopš ${date(company.vat.registered_on)}`
                                  : ""
                                : company.vat.excluded_on
                                  ? date(company.vat.excluded_on)
                                  : ""}
                            </small>
                          </>
                        ) : (
                          <Missing
                            title={`${unknown}: PVN maksātāju datu kopijā ieraksta nav`}
                          />
                        )}
                      </td>
                      <td>
                        {company.tax_rating?.value ? (
                          <span
                            title={company.tax_rating.description || undefined}
                          >
                            <strong className={styles.rating}>
                              {company.tax_rating.value}
                            </strong>
                            <small className={styles.hint}>
                              {company.tax_rating.description}
                              {company.tax_rating.date
                                ? ` · ${date(company.tax_rating.date)}`
                                : ""}
                            </small>
                          </span>
                        ) : (
                          <Missing />
                        )}
                      </td>
                      <td>
                        <RegisterCell company={company} />
                      </td>
                      <td>
                        <OfficialCell
                          company={company}
                          checked={!!result?.checks.official_records}
                        />
                      </td>
                      {result?.checks.state_aid && (
                        <td>
                          <StateAidCell
                            company={company}
                            sourceDate={stateAidDate}
                          />
                        </td>
                      )}
                      <td>
                        <SanctionsCell
                          company={company}
                          sourceDate={sanctionsSource}
                        />
                      </td>
                      {result?.checks.sanctions_lists && (
                        <td>
                          <ListsCell company={company} checked={listsChecked} />
                        </td>
                      )}
                      <td className={styles.pick}>
                        <input
                          type="checkbox"
                          checked={selected.includes(id)}
                          disabled={
                            !comparable ||
                            (!selected.includes(id) && selected.length >= 2)
                          }
                          title={
                            comparable
                              ? "Atzīmēt salīdzināšanai"
                              : "Salīdzināt var uzņēmumus ar 11 ciparu numuru"
                          }
                          aria-label={`Atzīmēt salīdzināšanai: ${company.name}`}
                          onChange={() => toggle(id)}
                        />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}
      <details className="browse-method company-data-note">
        <summary>
          Par datiem <ChevronDown size={12} aria-hidden="true" />
        </summary>
        <p>
          Reģistrācijas numurs atbilst tikai precīzi. Nosaukums atbilst tikai
          tad, ja tas sakrīt pilnībā, neņemot vērā garumzīmes, lielos burtus,
          pēdiņas un uzņēmējdarbības formu (SIA, AS u. c.). Ja precīzi atbilst
          vairāki uzņēmumi, izvēlies pareizo pats — nekas netiek izvēlēts
          automātiski. “Nav atrasts” rindās piedāvātie uzņēmumi tikai satur
          ievadītos vārdus.
        </p>
        <p>
          Finanšu dati ir no izvēlētā kalendārā gada pēdējā individuālā gada
          pārskata EUR — tāpat kā uzņēmumu atlasē. Peļņa ir peļņa pēc nodokļiem.
          “—” nozīmē, ka datu nav; publicēta nulle tiek rādīta kā 0. Ja izvēlētā
          gada pārskata nav, ir norādīts jaunākais pieejamais gads.
        </p>
        <p>
          UR ieraksti ir likvidācijas, darbības ierobežojumi, nodrošinājumi un
          maksātnespējas vai tiesiskās aizsardzības procesi no Uzņēmumu reģistra
          datu kopijas, kā arī VID apturētā saimnieciskā darbība. “Beigu datums
          nav norādīts” nozīmē tikai to, ka avotā nav beigu datuma. PVN un
          reitings ir no VID datu kopijām.
        </p>
        <p>
          UR sankcijas ir tikai Uzņēmumu reģistra sankciju datu kopijā
          reģistrētie ieraksti
          {sanctionsSource ? ` (faila datums ${date(sanctionsSource)})` : ""}.
          “Nav datu” nozīmē, ka šajā kopijā ieraksta nav; tas nav apliecinājums,
          ka uzņēmums nav sankciju sarakstos.
          {result?.checks.sanctions_lists
            ? ` Sankciju saraksti: uzņēmums un tā personas pārbaudīti pret ${listsChecked}. Identifikatora vai UR sasaistes atbilstība ir apstiprināta; vārda sakritība ir tikai iespējama un rādīta, ja to apstiprina dzimšanas datums vai saistība ar Latviju.`
            : " Sankciju sarakstu pārbaude šajā datubāzē vēl nav pieejama."}{" "}
          Licenču un atļauju pārbaude vēl nav pieejama.
        </p>
        <p>
          VID · PTAC: uzņēmums pēdējā publicētajā VID sarakstā par darba
          devējiem, kuru darbinieku vidējais mēneša atalgojums ir minimālās
          algas apmērā vai mazāks, un PTAC melnā saraksta, lēmumu un rakstveida
          apņemšanos ieraksti (CC0 atvērtie dati, sasaistīti pēc reģistrācijas
          numura). Ieraksta neesamība nav apliecinājums, ka pārkāpumu nav.
        </p>
        <p>
          Faili tiek nolasīti pārlūkā; serverim tiek nosūtīts tikai ierakstu
          saraksts. Sarakstu līdz 10 ierakstiem saglabā lapas adresē, garākus —
          tikai šajā lapā. CSV ietver visas rindas, arī neatrastās un nederīgās,
          ar pārbaudes statusu, pārskata gadu un pamatu, avota failu datumiem un
          saiti uz profilu.
        </p>
        <p>
          Vietējā uzņēmumu datu kopija:{" "}
          {result ? date(result.snapshot_at) : "—"}. Faila datums ir vietējās
          avota kopijas datums, nevis oficiālais datu aktualitātes datums.
        </p>
      </details>
    </main>
  );
}
