"use client";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Search, X } from "lucide-react";
import { animateDialogOpen } from "./dialog-motion";
import { useCompanySuggestions } from "./use-company-suggestions";
import { RecentViewTime } from "./recent-companies";
import {
  clearRecentCompanies,
  useRecentCompanies,
} from "./use-recent-companies";
import { statusLabel } from "@/lib/format";

export default function SiteSearch() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const dialog = useRef<HTMLDialogElement>(null),
    button = useRef<HTMLButtonElement>(null);
  const opener = useRef<HTMLElement | null>(null);
  const searchInput = useRef<HTMLInputElement>(null);
  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      if (
        (event.metaKey || event.ctrlKey) &&
        event.key.toLowerCase() === "k" &&
        !document.querySelector("dialog[open]")
      ) {
        event.preventDefault();
        opener.current = document.activeElement as HTMLElement;
        setOpen(true);
      }
    }
    document.addEventListener("keydown", shortcut);
    return () => document.removeEventListener("keydown", shortcut);
  }, []);
  useLayoutEffect(() => {
    const popup = dialog.current;
    if (!popup) return;
    if (!open) {
      popup.close();
      return;
    }
    popup.showModal();
    searchInput.current?.focus({ preventScroll: true });
    return animateDialogOpen(popup, button.current?.getBoundingClientRect(), {
      scale: 0.25,
      duration: 240,
    });
  }, [open]);
  const {
    items,
    similar,
    loading: busy,
    failed,
  } = useCompanySuggestions(query, 12, open);
  // With an empty field, recently viewed companies stand in as the options.
  const recent = useRecentCompanies();
  const recentItems = !query.trim() && recent ? recent.items : [];
  const options = (recentItems.length ? recentItems : items).map((item) =>
    "id" in item ? item.id : item.registration_number,
  );
  const now = Date.now();
  useEffect(() => setActive(0), [open, query]);
  function choose(id: string) {
    setOpen(false);
    setQuery("");
    router.push(`/company/${id}`);
  }
  return (
    <>
      <button
        ref={button}
        className="header-search text-action"
        aria-label="Meklēt uzņēmumu"
        onClick={(event) => {
          opener.current = event.currentTarget;
          setOpen(true);
        }}
      >
        <Search size={17} />
        <span>Meklēt</span>
      </button>
      <dialog
        ref={dialog}
        className="centrs-dialog site-search-dialog"
        aria-labelledby="site-search-title"
        onCancel={() => setOpen(false)}
        onClose={() => {
          setOpen(false);
          opener.current?.focus({ preventScroll: true });
        }}
      >
        <div className="section-title">
          <h2 id="site-search-title">Meklēt uzņēmumu</h2>
          <button
            className="text-action"
            aria-label="Aizvērt meklēšanu"
            onClick={() => setOpen(false)}
          >
            <X size={20} />
          </button>
        </div>
        {open && (
          <>
            <label className="preview-search">
              <Search size={18} />
              <input
                ref={searchInput}
                autoFocus
                role="combobox"
                aria-expanded={options.length > 0}
                aria-controls="site-search-results"
                aria-activedescendant={
                  options[active] ? `search-${options[active]}` : undefined
                }
                aria-autocomplete="list"
                aria-label="Nosaukums vai reģistrācijas numurs"
                placeholder="Nosaukums vai reģistrācijas numurs"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                autoComplete="off"
                onKeyDown={(event) => {
                  if (!options.length) return;
                  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
                    event.preventDefault();
                    const next =
                      (active +
                        (event.key === "ArrowDown" ? 1 : -1) +
                        options.length) %
                      options.length;
                    setActive(next);
                    document
                      .getElementById(`search-${options[next]}`)
                      ?.scrollIntoView({ block: "nearest" });
                  } else if (event.key === "Enter" && options[active]) {
                    event.preventDefault();
                    choose(options[active]);
                  }
                }}
              />
            </label>
            {recentItems.length > 0 && (
              <div className="site-search-recent">
                <p>Nesen skatītie uzņēmumi</p>
                <button
                  type="button"
                  className="text-action"
                  onClick={() => {
                    clearRecentCompanies();
                    searchInput.current?.focus({ preventScroll: true });
                  }}
                >
                  Notīrīt vēsturi
                </button>
              </div>
            )}
            <div className="preview-results" aria-live="polite">
              {busy ? (
                <p>Ielādē…</p>
              ) : failed ? (
                <p role="alert">Meklēšana neizdevās. Mēģini vēlreiz.</p>
              ) : query.trim().length >= 2 && !items.length ? (
                <p>Uzņēmumi nav atrasti.</p>
              ) : null}
              <div
                role="listbox"
                id="site-search-results"
                aria-label={
                  recentItems.length
                    ? "Nesen skatītie uzņēmumi"
                    : "Atrasti uzņēmumi"
                }
              >
                {recentItems.map((item, index) => (
                  <button
                    role="option"
                    id={`search-${item.id}`}
                    aria-selected={active === index}
                    key={item.id}
                    onMouseEnter={() => setActive(index)}
                    onClick={() => choose(item.id)}
                  >
                    <strong>{item.name}</strong>
                    <span>
                      {item.id} · skatīts{" "}
                      <RecentViewTime item={item} now={now} />
                    </span>
                  </button>
                ))}
                {items.map((company, index) => (
                  <button
                    role="option"
                    id={`search-${company.registration_number}`}
                    aria-selected={active === index}
                    key={company.registration_number}
                    onMouseEnter={() => setActive(index)}
                    onClick={() => choose(company.registration_number)}
                  >
                    <strong>{company.name}</strong>
                    <span>
                      {company.registration_number} ·{" "}
                      {statusLabel(company.status)}
                      {similar && " · līdzīgs nosaukums"}
                    </span>
                  </button>
                ))}
              </div>
            </div>
            <div style={{ display: "flex", gap: 20, flexWrap: "wrap" }}>
              <a
                className="text-action"
                href={`/?q=${encodeURIComponent(query.trim())}`}
              >
                Meklēt visos datos
              </a>
              <a
                className="text-action"
                href={`/companies?q=${encodeURIComponent(query.trim())}`}
              >
                Paplašinātā atlase
              </a>
            </div>
          </>
        )}
      </dialog>
    </>
  );
}
