"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  ArrowLeftRight,
  ChevronDown,
  Download,
  FileUp,
  LoaderCircle,
  Plus,
  Share2,
  Trash2,
  X,
} from "lucide-react";
import BrowseHeader from "./browse-header";
import CopyButton from "./copy-button";
import Select from "./select";
import { saveBlob } from "./discovery-export";
import {
  changeSavedLists,
  unavailableMessage,
  useSavedLists,
  type SaveResult,
} from "./use-saved-lists";
import { date, number, plural, statusLabel } from "@/lib/format";
import { comparisonUrl } from "@/lib/comparison";
import { compareTargets, type ScreeningResult } from "@/lib/screening";
import {
  addCompanies,
  changeMessage,
  createList,
  defaultListName,
  deleteList,
  exportFilename,
  importedCompanies,
  importedListName,
  listText,
  removeCompany,
  renameList,
  savedListNameLimit,
  savedListSize,
  savedListsLimit,
  savedNoteLimit,
  setNote,
  withSavedColumns,
  type SavedCompany,
  type SavedList,
} from "@/lib/saved-lists";
import styles from "./saved-lists.module.css";

type Options = { years: number[]; default_year: number | null };
type Live =
  | { kind: "idle" }
  | { kind: "loading"; key: string; previous: ScreeningResult | null }
  | { kind: "ready"; key: string; result: ScreeningResult }
  | { kind: "error"; key: string; message: string };

const unknown = "nav datu";
const importLimit = 1024 * 1024;
const companies = (count: number) =>
  `${number(count)} ${plural(count, "uzņēmums", "uzņēmumi")}`;

async function post(path: string, body: unknown, signal?: AbortSignal) {
  return fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
}

async function failure(response: Response, fallback: string) {
  const body = await response.json().catch(() => null);
  const detail = (body as { detail?: unknown } | null)?.detail;
  return typeof detail === "string" && detail ? detail : fallback;
}

const networkMessage = (error: unknown, fallback: string) =>
  error instanceof Error && error.message && error.message !== "Failed to fetch"
    ? error.message
    : fallback;

function resultMessage(result: SaveResult) {
  return result.ok
    ? ""
    : result.reason === "unavailable"
      ? unavailableMessage
      : changeMessage(result.reason);
}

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

/** The visitor's private note on one saved company, edited in place. */
function Note({ list, entry }: { list: SavedList; entry: SavedCompany }) {
  const id = useId();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(entry.note);
  const [error, setError] = useState("");
  const field = useRef<HTMLTextAreaElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  // Closing the editor (save, cancel, Escape) returns focus to its button.
  const wasEditing = useRef(false);
  useEffect(() => {
    if (editing) field.current?.focus();
    else if (wasEditing.current) toggle.current?.focus();
    wasEditing.current = editing;
  }, [editing]);
  if (!editing)
    return (
      <div className={styles.note}>
        {entry.note && <p className={styles.noteText}>{entry.note}</p>}
        <button
          ref={toggle}
          type="button"
          className="text-button"
          onClick={() => {
            setDraft(entry.note);
            setError("");
            setEditing(true);
          }}
        >
          {entry.note ? "Labot piezīmi" : "Pievienot piezīmi"}
        </button>
      </div>
    );
  return (
    <form
      className={styles.noteForm}
      onSubmit={(event) => {
        event.preventDefault();
        const result = changeSavedLists((lists) =>
          setNote(lists, list.id, entry.id, draft),
        );
        if (!result.ok) return setError(resultMessage(result));
        setEditing(false);
      }}
    >
      <label htmlFor={id} className="sr-only">
        Piezīme: {entry.name}
      </label>
      <textarea
        id={id}
        ref={field}
        value={draft}
        rows={3}
        maxLength={savedNoteLimit}
        aria-describedby={`${id}-count`}
        onChange={(event) => setDraft(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Escape") {
            event.preventDefault();
            setEditing(false);
          }
        }}
      />
      <div className={styles.noteActions}>
        <button type="submit" className={styles.small}>
          Saglabāt
        </button>
        <button
          type="button"
          className="text-button"
          onClick={() => setEditing(false)}
        >
          Atcelt
        </button>
        <span id={`${id}-count`} className={styles.count}>
          {draft.length} / {savedNoteLimit}
        </span>
      </div>
      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}
    </form>
  );
}

/** List name with rename and delete; delete asks once more inline. */
function ListHeader({
  list,
  onDeleted,
}: {
  list: SavedList;
  onDeleted: (name: string) => void;
}) {
  const id = useId();
  const [renaming, setRenaming] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [name, setName] = useState(list.name);
  const [error, setError] = useState("");
  const renameButton = useRef<HTMLButtonElement>(null);
  const deleteButton = useRef<HTMLButtonElement>(null);
  const field = useRef<HTMLInputElement>(null);
  const cancelDelete = useRef<HTMLButtonElement>(null);
  // Leaving the rename field or the delete question returns focus to the
  // control that opened it (the field and question unmount).
  const was = useRef({ renaming: false, confirming: false });
  useEffect(() => {
    if (renaming) field.current?.select();
    else if (was.current.renaming) renameButton.current?.focus();
    was.current.renaming = renaming;
  }, [renaming]);
  useEffect(() => {
    if (confirming) cancelDelete.current?.focus();
    else if (was.current.confirming) deleteButton.current?.focus();
    was.current.confirming = confirming;
  }, [confirming]);
  const count = list.companies.length;
  return (
    <div className={styles.listHead}>
      {renaming ? (
        <form
          className={styles.rename}
          onSubmit={(event) => {
            event.preventDefault();
            const result = changeSavedLists((lists) =>
              renameList(lists, list.id, name),
            );
            if (!result.ok) return setError(resultMessage(result));
            setRenaming(false);
          }}
        >
          <label htmlFor={id} className="sr-only">
            Saraksta nosaukums
          </label>
          <input
            id={id}
            ref={field}
            value={name}
            maxLength={savedListNameLimit}
            autoComplete="off"
            onChange={(event) => setName(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Escape") {
                event.preventDefault();
                setRenaming(false);
              }
            }}
          />
          <button type="submit" className={styles.small}>
            Saglabāt
          </button>
          <button
            type="button"
            className="text-button"
            onClick={() => setRenaming(false)}
          >
            Atcelt
          </button>
        </form>
      ) : (
        <h2 className={styles.listTitle}>{list.name}</h2>
      )}
      <p className={styles.listMeta}>
        {count} / {savedListSize} · izveidots{" "}
        {new Date(list.createdAt).toLocaleDateString("lv-LV")}
      </p>
      {!renaming && !confirming && (
        <div className={styles.listActions}>
          <button
            ref={renameButton}
            type="button"
            className="text-button"
            onClick={() => {
              setName(list.name);
              setError("");
              setRenaming(true);
            }}
          >
            Pārdēvēt
          </button>
          <button
            ref={deleteButton}
            type="button"
            className="text-button"
            onClick={() => setConfirming(true)}
          >
            Dzēst sarakstu
          </button>
        </div>
      )}
      {confirming && (
        <div
          className={styles.confirm}
          role="group"
          aria-label="Dzēst sarakstu"
        >
          <p>
            Dzēst sarakstu “{list.name}”
            {count ? ` ar ${companies(count)} un piezīmēm` : ""}? To nevar
            atsaukt.
          </p>
          <button
            type="button"
            className={styles.danger}
            onClick={() => {
              const result = changeSavedLists((lists) =>
                deleteList(lists, list.id),
              );
              if (!result.ok) return setError(resultMessage(result));
              onDeleted(list.name);
            }}
          >
            Dzēst
          </button>
          <button
            ref={cancelDelete}
            type="button"
            className="text-button"
            onClick={() => setConfirming(false)}
          >
            Atcelt
          </button>
        </div>
      )}
      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

export default function SavedLists() {
  const params = useSearchParams();
  const saved = useSavedLists();
  const lists = useMemo(() => saved?.lists ?? [], [saved]);
  const [chosen, setChosen] = useState<string | null>(() => params.get("list"));
  const active = lists.find((item) => item.id === chosen) ?? lists[0] ?? null;
  const ids = useMemo(
    () => active?.companies.map((entry) => entry.id) ?? [],
    [active],
  );
  const [year, setYear] = useState("");
  const [options, setOptions] = useState<Options | null>(null);
  const [live, setLive] = useState<Live>({ kind: "idle" });
  const [selected, setSelected] = useState<string[]>([]);
  const [message, setMessage] = useState<{ text: string; error?: boolean }>({
    text: "",
  });
  const [sharing, setSharing] = useState(false);
  const [includeNotes, setIncludeNotes] = useState(false);
  const [busy, setBusy] = useState<"" | "export" | "share" | "import">("");
  const [newName, setNewName] = useState("");
  const [creating, setCreating] = useState(false);
  const request = useRef<AbortController | null>(null);
  const heading = useRef<HTMLSpanElement>(null);
  // After creating, importing or deleting a list, focus moves to the list
  // now shown (or to the empty state's heading).
  const focusHeading = useRef(false);
  useEffect(() => {
    if (!focusHeading.current) return;
    focusHeading.current = false;
    (heading.current ?? document.getElementById("saved-empty"))?.focus();
  });
  const newId = useId();
  const shareId = useId();

  useEffect(() => {
    fetch("/api/v1/discovery/options")
      .then((response) => (response.ok ? response.json() : null))
      .then((data: Options | null) => data && setOptions(data))
      .catch(() => {});
  }, []);
  useEffect(() => () => request.current?.abort(), []);

  // A chosen list that no longer exists (deleted here or in another tab).
  useEffect(() => {
    if (saved && chosen && !lists.some((item) => item.id === chosen))
      setChosen(null);
  }, [saved, lists, chosen]);
  // The list id is kept in the address so a reload reopens it; it is random
  // and says nothing about the list's name, companies or notes.
  useEffect(() => {
    if (!saved) return;
    const search = active ? `?list=${encodeURIComponent(active.id)}` : "";
    if (window.location.search !== search)
      window.history.replaceState(null, "", "/saved" + search);
  }, [saved, active]);
  useEffect(() => {
    setSelected([]);
    setSharing(false);
  }, [active?.id]);

  const shown =
    live.kind === "ready"
      ? live.result
      : live.kind === "loading"
        ? live.previous
        : null;
  const byInput = useMemo(
    () => new Map(shown?.items.map((item) => [item.input, item]) ?? []),
    [shown],
  );
  // One bounded request for the whole list; refetched when the year changes
  // or a company is added that the last answer did not include.
  const key = `${year}|${ids.join(",")}`;
  const needed =
    ids.length > 0 &&
    (live.kind === "idle" ||
      (live.kind === "error" && live.key !== key) ||
      (live.kind !== "error" &&
        (live.key.split("|")[0] !== year ||
          ids.some((id) => !byInput.has(id)))));
  useEffect(() => {
    if (!needed) return;
    request.current?.abort();
    const abort = new AbortController();
    request.current = abort;
    setLive((current) => ({
      kind: "loading",
      key,
      previous: current.kind === "ready" ? current.result : null,
    }));
    post(
      "/api/v1/screening",
      { lines: ids, year: year ? Number(year) : null },
      abort.signal,
    )
      .then(async (response) => {
        if (!response.ok)
          throw new Error(
            await failure(response, "Neizdevās ielādēt pašreizējos datus."),
          );
        const result = (await response.json()) as ScreeningResult;
        if (!abort.signal.aborted) setLive({ kind: "ready", key, result });
      })
      .catch((error) => {
        if (abort.signal.aborted) return;
        setLive({
          kind: "error",
          key,
          message: networkMessage(
            error,
            "Neizdevās sazināties ar serveri. Mēģini vēlreiz.",
          ),
        });
      })
      .finally(() => {
        if (request.current === abort) request.current = null;
      });
    // `needed` captures the inputs; `key` identifies them.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [needed, key]);

  const names = useMemo(
    () =>
      new Map(
        [...byInput].flatMap(([input, item]) =>
          item.company ? [[input, item.company.name] as const] : [],
        ),
      ),
    [byInput],
  );
  const shownYear = shown?.year ?? (year ? Number(year) : null);
  const yearValue = year || String(shown?.year ?? options?.default_year ?? "");
  const targets = compareTargets(selected);
  const loading = live.kind === "loading";

  function create(event: React.FormEvent) {
    event.preventDefault();
    const name = newName.trim() || defaultListName(lists);
    let created = "";
    const result = changeSavedLists((current) => {
      const change = createList(current, name, Date.now());
      if (change.ok) created = change.lists[change.lists.length - 1].id;
      return change;
    });
    if (!result.ok)
      return setMessage({ text: resultMessage(result), error: true });
    setNewName("");
    setCreating(false);
    setChosen(created);
    setMessage({ text: `Izveidots saraksts “${name}”.` });
    focusHeading.current = true;
  }

  async function download(share: boolean) {
    if (!active || !ids.length || busy) return;
    setBusy(share ? "share" : "export");
    setMessage({ text: "Sagatavo CSV…" });
    try {
      const response = await post("/api/v1/screening.csv", {
        lines: ids,
        year: year ? Number(year) : null,
      });
      if (!response.ok)
        throw new Error(
          await failure(response, "Neizdevās sagatavot CSV. Mēģini vēlreiz."),
        );
      const notes = share ? includeNotes : true;
      const text = withSavedColumns(await response.text(), active, notes);
      saveBlob(
        new Blob([text], { type: "text/csv;charset=utf-8" }),
        exportFilename(active.name, shownYear, shown?.snapshot_at ?? null),
      );
      setMessage({
        text: `CSV lejupielādēts: ${companies(ids.length)}${notes ? ", ar piezīmēm" : ", bez piezīmēm"}.`,
      });
    } catch (error) {
      setMessage({
        text: networkMessage(error, "Neizdevās sagatavot CSV. Mēģini vēlreiz."),
        error: true,
      });
    } finally {
      setBusy("");
    }
  }

  async function importFile(file: File) {
    if (file.size > importLimit)
      return setMessage({
        text: "Fails ir lielāks par 1 MB. Izvēlies saraksta failu.",
        error: true,
      });
    if (lists.length >= savedListsLimit)
      return setMessage({ text: changeMessage("lists_full"), error: true });
    setBusy("import");
    setMessage({ text: "Nolasa failu…" });
    try {
      const text = await file.text();
      const found = importedCompanies(text);
      if (!found.length)
        throw new Error("Failā nav atrasts neviens reģistrācijas numurs.");
      const taken = found.slice(0, savedListSize);
      const response = await post("/api/v1/screening", {
        lines: taken.map((entry) => entry.id),
      });
      if (!response.ok)
        throw new Error(
          await failure(response, "Neizdevās pārbaudīt faila uzņēmumus."),
        );
      const result = (await response.json()) as ScreeningResult;
      const current = new Map(
        result.items.flatMap((item) =>
          item.company ? [[item.input, item.company] as const] : [],
        ),
      );
      const accepted = taken.filter((entry) => current.has(entry.id));
      const missing = taken.length - accepted.length;
      if (!accepted.length)
        throw new Error(
          "Neviens faila reģistrācijas numurs nav atrasts pašreizējā datu kopijā.",
        );
      const fileName =
        importedListName(text) ||
        file.name
          .replace(/\.[^.]+$/, "")
          .replace(/[_-]+/g, " ")
          .trim() ||
        defaultListName(lists);
      // Re-importing one's own export should not look like the original.
      const name = lists.some(
        (item) => item.name.toLowerCase() === fileName.toLowerCase(),
      )
        ? `${fileName.slice(0, savedListNameLimit - 12)} (importēts)`
        : fileName;
      let created = "";
      const change = changeSavedLists((stored) => {
        const made = createList(stored, name, Date.now());
        if (!made.ok) return made;
        created = made.lists[made.lists.length - 1].id;
        return addCompanies(
          made.lists,
          created,
          accepted.map((entry) => ({
            id: entry.id,
            name: current.get(entry.id)!.name,
            note: entry.note,
            addedAt: entry.addedAt ?? undefined,
          })),
          Date.now(),
        );
      });
      if (!change.ok) throw new Error(resultMessage(change));
      setChosen(created);
      setMessage({
        text: [
          `Importēts saraksts “${name}”: ${companies(accepted.length)}.`,
          missing
            ? `Nav atrasti pašreizējā datu kopijā un nav pievienoti: ${companies(missing)}.`
            : "",
          found.length > savedListSize
            ? `Failā bija ${companies(found.length)}; importēti pirmie ${savedListSize}.`
            : "",
        ]
          .filter(Boolean)
          .join(" "),
      });
      focusHeading.current = true;
    } catch (error) {
      setMessage({
        text: networkMessage(error, "Neizdevās importēt sarakstu."),
        error: true,
      });
    } finally {
      setBusy("");
    }
  }

  function remove(entry: SavedCompany, name: string) {
    if (!active) return;
    const result = changeSavedLists((current) =>
      removeCompany(current, active.id, entry.id),
    );
    setSelected((value) => value.filter((id) => id !== entry.id));
    setMessage(
      result.ok
        ? { text: `${name} izņemts no saraksta.` }
        : { text: resultMessage(result), error: true },
    );
  }

  function toggle(id: string) {
    setSelected((value) =>
      value.includes(id)
        ? value.filter((item) => item !== id)
        : value.length < 2
          ? [...value, id]
          : value,
    );
  }

  const importControl = (
    <label className={styles.tool} aria-busy={busy === "import" || undefined}>
      {busy === "import" ? (
        <LoaderCircle size={15} className="spin" aria-hidden="true" />
      ) : (
        <FileUp size={15} aria-hidden="true" />
      )}
      Importēt sarakstu
      <input
        type="file"
        className="sr-only"
        accept=".csv,.txt,text/csv,text/plain"
        disabled={!!busy}
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file) void importFile(file);
        }}
      />
    </label>
  );
  const createForm = (
    <form className={styles.create} onSubmit={create}>
      <label htmlFor={newId}>Jauna saraksta nosaukums</label>
      <div className={styles.createRow}>
        <input
          id={newId}
          value={newName}
          maxLength={savedListNameLimit}
          placeholder={defaultListName(lists)}
          autoComplete="off"
          autoFocus={lists.length > 0}
          onChange={(event) => setNewName(event.target.value)}
        />
        <button type="submit" className={styles.primary}>
          Izveidot
        </button>
        {lists.length > 0 && (
          <button
            type="button"
            className="text-button"
            onClick={() => setCreating(false)}
          >
            Atcelt
          </button>
        )}
      </div>
    </form>
  );
  const status = (
    <p
      className={styles.message}
      data-tone={message.error ? "error" : undefined}
      role={message.error ? "alert" : "status"}
    >
      {message.text}
    </p>
  );

  return (
    <main id="main" className={`browse-page ${styles.page}`}>
      <BrowseHeader title="Saglabātie uzņēmumi">
        <Link href="/companies">Uzņēmumu atlase</Link>
        <Link href="/screening">Pārbaudīt sarakstu (līdz 50)</Link>
      </BrowseHeader>
      <p className={styles.intro}>
        Saraksti un piezīmes glabājas tikai šajā pārlūkā — bez konta, netiek
        sūtīti serverim un nav pieejami citās ierīcēs.{" "}
        <Link href="/cookies#saved-lists">Kā tos dzēst</Link>
      </p>
      {!saved ? (
        <p role="status">Ielādē saglabātos sarakstus…</p>
      ) : !saved.available ? (
        <p className={styles.error} role="alert">
          {unavailableMessage}
        </p>
      ) : !active ? (
        <section className={styles.empty} aria-labelledby="saved-empty">
          <h2 id="saved-empty" tabIndex={-1}>
            Vēl nav neviena saraksta
          </h2>
          <p>
            Uzņēmuma profilā spied <strong>Saglabāt</strong>, saglabā uzņēmumus
            no <Link href="/companies">uzņēmumu atlases</Link> vai visu{" "}
            <Link href="/screening">pārbaudes</Link> sarakstu. Var arī izveidot
            tukšu sarakstu vai importēt agrāk lejupielādētu saraksta failu.
          </p>
          {createForm}
          <div className={styles.tools}>{importControl}</div>
          {status}
        </section>
      ) : (
        <>
          <div className={styles.tabs}>
            <nav aria-label="Saraksti">
              <ul>
                {lists.map((item) => (
                  <li key={item.id}>
                    <button
                      type="button"
                      aria-current={item.id === active.id || undefined}
                      onClick={() => {
                        setChosen(item.id);
                        setMessage({ text: "" });
                      }}
                    >
                      <span>{item.name}</span>
                      <small>{item.companies.length}</small>
                    </button>
                  </li>
                ))}
              </ul>
            </nav>
            {!creating && lists.length < savedListsLimit && (
              <button
                type="button"
                className={styles.tool}
                onClick={() => setCreating(true)}
              >
                <Plus size={15} aria-hidden="true" />
                Jauns saraksts
              </button>
            )}
            {importControl}
          </div>
          {creating && createForm}
          <section
            className={`browse-results ${styles.results}`}
            aria-labelledby="saved-list-title"
            aria-busy={loading}
          >
            <span
              id="saved-list-title"
              ref={heading}
              tabIndex={-1}
              className="sr-only"
            >
              Saraksts: {active.name}
            </span>
            <ListHeader
              key={active.id}
              list={active}
              onDeleted={(name) => {
                setChosen(null);
                setMessage({ text: `Saraksts “${name}” dzēsts.` });
                // The next list (if any) is shown; its heading takes focus.
                focusHeading.current = true;
              }}
            />
            <p className={styles.live}>
              Rādītāji tiek ielādēti no jauna katru reizi no pašreizējās datu
              kopijas
              {shown ? ` (${date(shown.snapshot_at)})` : ""}. Saraksts saglabā
              tikai uzņēmumus un tavas piezīmes, nevis skaitļus, tāpēc pēc datu
              atjaunošanas vērtības var mainīties.
            </p>
            {ids.length > 0 && (
              <div className={styles.toolbar}>
                {options && (
                  <Select
                    label="Pārskata gads"
                    showLabel
                    value={yearValue}
                    options={options.years.map((value) => ({
                      value: String(value),
                      label: String(value),
                    }))}
                    onValueChange={setYear}
                  />
                )}
                <button
                  type="button"
                  className={styles.tool}
                  onClick={() => void download(false)}
                  aria-busy={busy === "export" || undefined}
                  title="Pašreizējie dati, saraksta nosaukums, pievienošanas datums un piezīmes"
                >
                  <Download size={15} aria-hidden="true" />
                  <span className={styles.verb}>Lejupielādēt </span>CSV
                </button>
                <button
                  type="button"
                  className={styles.tool}
                  aria-expanded={sharing}
                  aria-controls={shareId}
                  onClick={() => setSharing(!sharing)}
                >
                  <Share2 size={15} aria-hidden="true" />
                  Kopīgot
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
                    title="Atzīmē sarakstā 2 uzņēmumus, lai tos salīdzinātu"
                    aria-label="Salīdzināt — atzīmē sarakstā 2 uzņēmumus"
                    onClick={() =>
                      setMessage({
                        text: "Atzīmē sarakstā 2 uzņēmumus, lai tos salīdzinātu.",
                      })
                    }
                  >
                    <ArrowLeftRight size={15} aria-hidden="true" />
                    Salīdzināt
                    {selected.length ? ` (${selected.length}/2)` : ""}
                  </button>
                )}
              </div>
            )}
            {sharing && ids.length > 0 && (
              <div id={shareId} className={styles.share}>
                <div className={styles.shareHead}>
                  <h3>Kopīgot sarakstu</h3>
                  <button
                    type="button"
                    className={styles.iconButton}
                    aria-label="Aizvērt kopīgošanu"
                    onClick={() => setSharing(false)}
                  >
                    <X size={17} aria-hidden="true" />
                  </button>
                </div>
                <p>
                  Saraksts glabājas tikai šajā pārlūkā, tāpēc kopīgošanas saites
                  nav. Kopīgo failu: saņēmējs to var atvērt izklājlapā vai
                  importēt savos saglabātajos sarakstos. Failā ir rādītāji, to
                  pārskata gads un pamats, avota failu datumi un datu kopijas
                  datums lejupielādes brīdī.
                </p>
                <label className={styles.check}>
                  <input
                    type="checkbox"
                    checked={includeNotes}
                    onChange={(event) => setIncludeNotes(event.target.checked)}
                  />
                  Iekļaut manas piezīmes
                </label>
                <div className={styles.shareActions}>
                  <button
                    type="button"
                    className={styles.primary}
                    onClick={() => void download(true)}
                    aria-busy={busy === "share" || undefined}
                  >
                    <Download size={15} aria-hidden="true" />
                    Lejupielādēt failu
                  </button>
                  <CopyButton
                    value={listText(active, names)}
                    label="Kopēt numurus un nosaukumus"
                  />
                </div>
                <small>
                  Nokopēto sarakstu (bez piezīmēm) var ielīmēt izklājlapā vai{" "}
                  <Link href="/screening">uzņēmumu pārbaudē</Link>.
                </small>
              </div>
            )}
            {status}
            {live.kind === "error" && (
              <p className={styles.error} role="alert">
                {live.message}{" "}
                <button
                  type="button"
                  className="text-button"
                  onClick={() => setLive({ kind: "idle" })}
                >
                  Mēģināt vēlreiz
                </button>
              </p>
            )}
            {!ids.length ? (
              <p className={styles.emptyList}>
                Sarakstā vēl nav uzņēmumu. Atver uzņēmuma profilu un spied{" "}
                <strong>Saglabāt</strong> vai saglabā uzņēmumus no{" "}
                <Link href="/companies">uzņēmumu atlases</Link>.
              </p>
            ) : (
              <div
                className={styles.scroller}
                tabIndex={0}
                role="region"
                aria-label={`Saraksta “${active.name}” uzņēmumi`}
              >
                <table className={styles.table}>
                  <caption className="sr-only">
                    {active.name} · pašreizējie dati
                    {shownYear ? ` · ${shownYear}. gada` : ""} individuālie gada
                    pārskati EUR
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
                      <th scope="col" className={styles.pick}>
                        <span className="sr-only">Atzīmēt salīdzināšanai</span>
                        <ArrowLeftRight size={14} aria-hidden="true" />
                      </th>
                      <th scope="col">
                        <span className="sr-only">Izņemt</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {active.companies.map((entry) => {
                      const item = byInput.get(entry.id);
                      const company = item?.company ?? null;
                      const name = company?.name ?? entry.name;
                      const report = company?.financial ?? null;
                      const comparable = !!company && /^\d{11}$/.test(entry.id);
                      const reportTitle = `${unknown}: nav ${shownYear ?? "izvēlētā"}. gada individuālā gada pārskata EUR`;
                      const metric = (value: number | null | undefined) =>
                        !item ? (
                          <span className={styles.pending}>
                            {loading ? "…" : ""}
                          </span>
                        ) : !company ? (
                          <Missing
                            title={`${unknown}: uzņēmums nav atrasts pašreizējā datu kopijā`}
                          />
                        ) : report ? (
                          <Amount value={value} />
                        ) : (
                          <Missing title={reportTitle} />
                        );
                      return (
                        <tr
                          key={entry.id}
                          data-missing={(item && !company) || undefined}
                        >
                          <th scope="row" className={styles.identity}>
                            <Link
                              className={styles.name}
                              href={`/company/${encodeURIComponent(entry.id)}`}
                            >
                              {name}
                            </Link>
                            <span className={styles.meta}>
                              {entry.id}
                              {company?.legal_form
                                ? ` · ${company.legal_form}`
                                : ""}{" "}
                              · pievienots{" "}
                              {new Date(entry.addedAt).toLocaleDateString(
                                "lv-LV",
                              )}
                            </span>
                            {item && !company && (
                              <span className={styles.warning}>
                                Nav atrasts pašreizējā datu kopijā
                              </span>
                            )}
                            <Note list={active} entry={entry} />
                          </th>
                          <td>
                            {company ? (
                              <>
                                <span
                                  className={styles.badge}
                                  data-status={company.status}
                                >
                                  {statusLabel(company.status)}
                                </span>
                                {company.terminated_on && (
                                  <small className={styles.hint}>
                                    izslēgts {date(company.terminated_on)}
                                  </small>
                                )}
                              </>
                            ) : (
                              metric(null)
                            )}
                          </td>
                          <td>
                            {!company ? (
                              metric(null)
                            ) : company.industry ? (
                              <span
                                title={`VID ${company.industry_year ?? ""}`}
                              >
                                NACE {company.industry}
                              </span>
                            ) : (
                              <Missing
                                title={`${unknown}: VID NACE kods nav`}
                              />
                            )}
                            {company?.municipality && (
                              <small className={styles.hint}>
                                {company.municipality}
                              </small>
                            )}
                          </td>
                          <td className={styles.number}>
                            {metric(report?.turnover)}
                            {item &&
                              company &&
                              !report &&
                              company.latest_report_year != null && (
                                <small className={styles.hint}>
                                  jaunākais: {company.latest_report_year}
                                </small>
                              )}
                          </td>
                          <td className={styles.number}>
                            {metric(report?.profit_after_tax)}
                          </td>
                          <td className={styles.number}>
                            {metric(report?.employees)}
                          </td>
                          <td className={styles.number}>
                            {metric(report?.equity)}
                          </td>
                          <td className={styles.pick}>
                            <input
                              type="checkbox"
                              checked={selected.includes(entry.id)}
                              disabled={
                                !comparable ||
                                (!selected.includes(entry.id) &&
                                  selected.length >= 2)
                              }
                              title={
                                comparable
                                  ? "Atzīmēt salīdzināšanai"
                                  : "Salīdzināt var uzņēmumus ar 11 ciparu numuru, kas atrasti datu kopijā"
                              }
                              aria-label={`Atzīmēt salīdzināšanai: ${name}`}
                              onChange={() => toggle(entry.id)}
                            />
                          </td>
                          <td className={styles.remove}>
                            <button
                              type="button"
                              className={styles.iconButton}
                              aria-label={`Izņemt no saraksta: ${name}`}
                              title="Izņemt no saraksta"
                              onClick={() => remove(entry, name)}
                            >
                              <Trash2 size={16} aria-hidden="true" />
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
            {loading && (
              <p className={styles.loading} role="status">
                <LoaderCircle size={14} className="spin" aria-hidden="true" />{" "}
                Ielādē pašreizējos datus…
              </p>
            )}
          </section>
        </>
      )}
      <details className="browse-method company-data-note">
        <summary>
          Par saglabātajiem sarakstiem{" "}
          <ChevronDown size={12} aria-hidden="true" />
        </summary>
        <p>
          Sarakstā glabājas uzņēmuma reģistrācijas numurs, nosaukums
          saglabāšanas brīdī, pievienošanas laiks un tava piezīme. Līdz{" "}
          {savedListsLimit} sarakstiem, katrā līdz {savedListSize} uzņēmumiem,
          piezīme līdz {savedNoteLimit} rakstzīmēm. Tie glabājas pārlūka
          localStorage, līdz tos izdzēs šeit, sīkdatņu lapā vai pārlūka
          iestatījumos.
        </p>
        <p>
          Rādītāji netiek iesaldēti: atverot sarakstu, visu uzņēmumu pašreizējie
          dati tiek ielādēti vienā pieprasījumā tāpat kā uzņēmumu pārbaudē
          (serverim tiek nosūtīti tikai reģistrācijas numuri, ne saraksta
          nosaukums vai piezīmes). Finanšu dati ir no izvēlētā kalendārā gada
          pēdējā individuālā gada pārskata EUR. “—” nozīmē, ka datu nav;
          publicēta nulle tiek rādīta kā 0.
        </p>
        <p>
          CSV satur pārbaudes kolonnas (statuss, NACE, rādītāji, PVN, VID
          reitings, UR ieraksti, avota failu datumi, datu kopijas datums) un
          saraksta kolonnas saved_list, saved_on un — ja izvēlēts — note.
          Importējot failu, tiek izveidots jauns saraksts no tā reģistrācijas
          numuriem; uzņēmumi, kas pašreizējā datu kopijā nav atrasti, netiek
          pievienoti.
        </p>
        <p>
          Vietējā uzņēmumu datu kopija: {shown ? date(shown.snapshot_at) : "—"}.
          Faila datums ir vietējās avota kopijas datums, nevis oficiālais datu
          aktualitātes datums.
        </p>
      </details>
    </main>
  );
}
