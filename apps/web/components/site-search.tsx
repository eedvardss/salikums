"use client";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Search, X } from "lucide-react";
import type { Company } from "@/lib/types";

export default function SiteSearch() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<Company[]>([]);
  const [active, setActive] = useState(0);
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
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
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const from = button.current?.getBoundingClientRect(),
      to = popup.getBoundingClientRect();
    const x = from ? from.left + from.width / 2 - to.left - to.width / 2 : 0;
    const y = from ? from.top + from.height / 2 - to.top - to.height / 2 : 8;
    const animation = popup.animate(
      [
        { opacity: 0, transform: `translate(${x}px,${y}px) scale(.25)` },
        { opacity: 1, transform: "translate(0,0) scale(1)" },
      ],
      { duration: 240, easing: "cubic-bezier(.16,1,.3,1)" },
    );
    return () => animation.cancel();
  }, [open]);
  useEffect(() => {
    setItems([]);
    setError("");
    setActive(0);
    if (!open || query.trim().length < 2) {
      setBusy(false);
      return;
    }
    const abort = new AbortController();
    setBusy(true);
    const timer = setTimeout(async () => {
      try {
        const response = await fetch(
          `/api/v1/companies?q=${encodeURIComponent(query.trim())}&limit=12`,
          { signal: abort.signal },
        );
        if (!response.ok) throw Error();
        const data = await response.json();
        if (!abort.signal.aborted) setItems(data.items);
      } catch {
        if (!abort.signal.aborted)
          setError("Meklēšana neizdevās. Mēģini vēlreiz.");
      } finally {
        if (!abort.signal.aborted) setBusy(false);
      }
    }, 200);
    return () => {
      abort.abort();
      clearTimeout(timer);
    };
  }, [open, query]);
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
                aria-expanded={items.length > 0}
                aria-controls="site-search-results"
                aria-activedescendant={
                  items[active]
                    ? `search-${items[active].registration_number}`
                    : undefined
                }
                aria-autocomplete="list"
                aria-label="Nosaukums vai reģistrācijas numurs"
                placeholder="Nosaukums vai reģistrācijas numurs"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                autoComplete="off"
                onKeyDown={(event) => {
                  if (!items.length) return;
                  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
                    event.preventDefault();
                    const next =
                      (active +
                        (event.key === "ArrowDown" ? 1 : -1) +
                        items.length) %
                      items.length;
                    setActive(next);
                    document
                      .getElementById(
                        `search-${items[next].registration_number}`,
                      )
                      ?.scrollIntoView({ block: "nearest" });
                  } else if (event.key === "Enter") {
                    event.preventDefault();
                    choose(items[active].registration_number);
                  }
                }}
              />
            </label>
            <div className="preview-results" aria-live="polite">
              {busy ? (
                <p>Ielādē…</p>
              ) : error ? (
                <p role="alert">{error}</p>
              ) : query.trim().length >= 2 && !items.length ? (
                <p>Uzņēmumi nav atrasti.</p>
              ) : null}
              <div
                role="listbox"
                id="site-search-results"
                aria-label="Atrasti uzņēmumi"
              >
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
                      {company.status === "active" ? "Aktīvs" : "Neaktīvs"}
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
