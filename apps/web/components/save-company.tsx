"use client";

import { useId, useLayoutEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowRight, Bookmark, BookmarkCheck, X } from "lucide-react";
import { number, plural } from "@/lib/format";
import {
  addCompanies,
  changeMessage,
  createList,
  defaultListName,
  listsWith,
  removeCompany,
  savedListNameLimit,
  savedListSize,
  savedListsLimit,
} from "@/lib/saved-lists";
import { animateDialogOpen } from "./dialog-motion";
import {
  changeSavedLists,
  unavailableMessage,
  useSavedLists,
  type SaveResult,
} from "./use-saved-lists";
import styles from "./save-company.module.css";

export type SaveSubject = { id: string; name: string };
export type SaveRequest = {
  companies: SaveSubject[];
  /** Several companies at once (from /screening): lists get an "add all" action. */
  bulk?: boolean;
  /** What the companies are, for the dialog's subtitle. */
  label?: string;
};

const companies = (count: number) =>
  `${number(count)} ${plural(count, "uzņēmums", "uzņēmumi")}`;

/**
 * The "Saglabāt sarakstā" dialog. One instance serves a whole page; `request`
 * opens it, and focus returns to `opener` when it closes.
 */
export function SaveDialog({
  request,
  opener,
  onClose,
}: {
  request: SaveRequest | null;
  opener: React.RefObject<HTMLElement | null>;
  onClose: () => void;
}) {
  const titleId = useId();
  const inputId = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const saved = useSavedLists();
  const lists = saved?.lists ?? [];
  const [name, setName] = useState("");
  const [message, setMessage] = useState<{ text: string; error?: boolean }>({
    text: "",
  });
  const [lastList, setLastList] = useState<string | null>(null);
  const open = !!request;
  const subjects = request?.companies ?? [];
  const single = subjects.length === 1 && !request?.bulk ? subjects[0] : null;

  useLayoutEffect(() => {
    const popup = dialog.current;
    if (!popup) return;
    if (!open) {
      if (popup.open) popup.close();
      return;
    }
    setName("");
    setMessage({ text: "" });
    setLastList(null);
    const origin = opener.current?.getBoundingClientRect();
    if (!popup.open) popup.showModal();
    const width = popup.getBoundingClientRect().width;
    return animateDialogOpen(popup, origin, {
      scale: origin
        ? Math.max(0.12, Math.min(0.4, origin.width / width))
        : 0.96,
      duration: 240,
    });
  }, [open, opener]);

  function report(result: SaveResult, success: string, listId?: string) {
    if (result.ok) {
      setMessage({ text: success });
      if (listId) setLastList(listId);
    } else
      setMessage({
        text:
          result.reason === "unavailable"
            ? unavailableMessage
            : changeMessage(result.reason),
        error: true,
      });
    return result.ok;
  }

  function toggle(listId: string, listName: string, member: boolean) {
    if (!single) return;
    const result = changeSavedLists((current) =>
      member
        ? removeCompany(current, listId, single.id)
        : addCompanies(current, listId, [single], Date.now()),
    );
    report(
      result,
      member
        ? `Izņemts no saraksta “${listName}”.`
        : `Pievienots sarakstam “${listName}”.`,
      member ? undefined : listId,
    );
  }

  function addAll(listId: string, listName: string, before: number) {
    let after = before;
    const result = changeSavedLists((current) => {
      const change = addCompanies(current, listId, subjects, Date.now());
      if (change.ok)
        after =
          change.lists.find((item) => item.id === listId)?.companies.length ??
          before;
      return change;
    });
    const added = after - before;
    report(
      result,
      added
        ? `Pievienots sarakstam “${listName}”: ${companies(added)}.`
        : `Visi uzņēmumi jau ir sarakstā “${listName}”.`,
      listId,
    );
  }

  function create(event: React.FormEvent) {
    event.preventDefault();
    const listName = name.trim() || defaultListName(lists);
    let listId = "";
    const result = changeSavedLists((current) => {
      const created = createList(current, listName, Date.now());
      if (!created.ok) return created;
      listId = created.lists[created.lists.length - 1].id;
      return subjects.length
        ? addCompanies(created.lists, listId, subjects, Date.now())
        : created;
    });
    if (
      report(
        result,
        subjects.length
          ? `Izveidots saraksts “${listName}”: ${companies(subjects.length)}.`
          : `Izveidots saraksts “${listName}”.`,
        listId,
      )
    )
      setName("");
  }

  const close = () => dialog.current?.close();
  const member = single ? listsWith(lists, single.id) : [];
  return (
    <dialog
      ref={dialog}
      className={`centrs-dialog ${styles.dialog}`}
      aria-labelledby={titleId}
      onClose={() => {
        onClose();
        opener.current?.focus({ preventScroll: true });
      }}
    >
      {open && (
        <>
          <div className={styles.head}>
            <h2 id={titleId}>Saglabāt sarakstā</h2>
            <button
              type="button"
              className={styles.close}
              onClick={close}
              aria-label="Aizvērt"
            >
              <X size={20} aria-hidden="true" />
            </button>
          </div>
          <p className={styles.subject}>
            {single
              ? single.name
              : request?.label || companies(subjects.length)}
          </p>
          {saved && !saved.available ? (
            <p className={styles.error} role="alert">
              {unavailableMessage}
            </p>
          ) : (
            <>
              {lists.length > 0 && (
                <ul className={styles.lists} aria-label="Saraksti">
                  {lists.map((item) => {
                    const count = item.companies.length;
                    const inList = member.includes(item.id);
                    const full = count >= savedListSize;
                    const size = `${count} / ${savedListSize}`;
                    return single ? (
                      <li key={item.id}>
                        <label
                          className={styles.list}
                          data-disabled={(full && !inList) || undefined}
                        >
                          <input
                            type="checkbox"
                            checked={inList}
                            disabled={full && !inList}
                            onChange={() => toggle(item.id, item.name, inList)}
                          />
                          <span className={styles.listName}>{item.name}</span>
                          <small>
                            {full && !inList ? `pilns · ${size}` : size}
                          </small>
                        </label>
                      </li>
                    ) : (
                      <li key={item.id} className={styles.list}>
                        <span className={styles.listName}>{item.name}</span>
                        <small>{size}</small>
                        <button
                          type="button"
                          className={styles.add}
                          onClick={() => addAll(item.id, item.name, count)}
                          aria-label={`Pievienot sarakstam ${item.name}`}
                        >
                          Pievienot
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}
              {lists.length < savedListsLimit ? (
                <form className={styles.create} onSubmit={create}>
                  <label htmlFor={inputId}>
                    {lists.length ? "Jauns saraksts" : "Saraksta nosaukums"}
                  </label>
                  <div className={styles.createRow}>
                    <input
                      id={inputId}
                      value={name}
                      maxLength={savedListNameLimit}
                      placeholder={defaultListName(lists)}
                      autoComplete="off"
                      onChange={(event) => setName(event.target.value)}
                    />
                    <button type="submit" className={styles.primary}>
                      {subjects.length ? "Izveidot un saglabāt" : "Izveidot"}
                    </button>
                  </div>
                </form>
              ) : (
                <p className={styles.hint}>{changeMessage("lists_full")}</p>
              )}
            </>
          )}
          <p
            className={styles.message}
            data-tone={message.error ? "error" : undefined}
            role={message.error ? "alert" : "status"}
          >
            {message.text}
          </p>
          <div className={styles.foot}>
            <small>
              Saraksti un piezīmes glabājas tikai šajā pārlūkā, netiek sūtīti
              serverim.
            </small>
            <Link
              href={
                lastList
                  ? `/saved?list=${encodeURIComponent(lastList)}`
                  : "/saved"
              }
              className={styles.open}
            >
              Saglabātie saraksti <ArrowRight size={14} aria-hidden="true" />
            </Link>
          </div>
        </>
      )}
    </dialog>
  );
}

/** Whether a company is in any saved list (false until hydration). */
export function useIsSaved(id: string) {
  const saved = useSavedLists();
  return !!saved && listsWith(saved.lists, id).length > 0;
}

/** Profile hero control: "Saglabāt" / "Saglabāts" with its own dialog. */
export function SaveCompanyButton({ company }: { company: SaveSubject }) {
  const opener = useRef<HTMLButtonElement>(null);
  const [request, setRequest] = useState<SaveRequest | null>(null);
  const isSaved = useIsSaved(company.id);
  return (
    <>
      <button
        ref={opener}
        type="button"
        className="button"
        aria-haspopup="dialog"
        onClick={() => setRequest({ companies: [company] })}
      >
        {isSaved ? (
          <BookmarkCheck size={15} aria-hidden="true" />
        ) : (
          <Bookmark size={15} aria-hidden="true" />
        )}
        {isSaved ? "Saglabāts" : "Saglabāt"}
      </button>
      <SaveDialog
        request={request}
        opener={opener}
        onClose={() => setRequest(null)}
      />
    </>
  );
}

/** Icon-only trigger for result rows; the page owns the single dialog. */
export function SaveCompanyIcon({
  company,
  className,
  onOpen,
}: {
  company: SaveSubject;
  className?: string;
  onOpen: (company: SaveSubject, element: HTMLButtonElement) => void;
}) {
  const isSaved = useIsSaved(company.id);
  return (
    <button
      type="button"
      className={className}
      aria-haspopup="dialog"
      aria-label={`${isSaved ? "Saglabāts" : "Saglabāt"}: ${company.name}`}
      title={isSaved ? "Saglabāts sarakstā" : "Saglabāt sarakstā"}
      data-saved={isSaved || undefined}
      onClick={(event) => onOpen(company, event.currentTarget)}
    >
      {isSaved ? (
        <BookmarkCheck size={17} aria-hidden="true" />
      ) : (
        <Bookmark size={17} aria-hidden="true" />
      )}
    </button>
  );
}
