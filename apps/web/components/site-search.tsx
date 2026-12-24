"use client";
import { useEffect, useState, type KeyboardEvent, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { Search, X } from "lucide-react";
import { statusLabel } from "@shared/lib/format";
import { RecentViewTime } from "@shared/components/recent-companies";
import { useCompanySuggestions } from "@shared/components/use-company-suggestions";
import {
  clearRecentCompanies,
  useRecentCompanies,
} from "@shared/components/use-recent-companies";
import { useSearchDialog } from "@shared/components/use-search-dialog";

const optionId = (registrationNumber: string) => `search-${registrationNumber}`;

/** The header's company search, available on every page. */
export default function SiteSearch() {
  const router = useRouter();
  const { open, openFrom, close, onClosed, dialog, button, input } =
    useSearchDialog();
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const { items, similar, loading, failed } = useCompanySuggestions(
    query,
    12,
    open,
  );
  // With an empty field, recently viewed companies stand in as the options.
  const recent = useRecentCompanies();
  const recentItems = !query.trim() && recent ? recent.items : [];
  const options = (recentItems.length ? recentItems : items).map((item) =>
    "id" in item ? item.id : item.registration_number,
  );
  const now = Date.now();
  useEffect(() => setActive(0), [open, query]);
  function choose(id: string) {
    close();
    setQuery("");
    router.push(`/company/${id}`);
  }
  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (!options.length) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : -1;
      const next = (active + step + options.length) % options.length;
      setActive(next);
      document
        .getElementById(optionId(options[next]))
        ?.scrollIntoView({ block: "nearest" });
    } else if (event.key === "Enter" && options[active]) {
      event.preventDefault();
      choose(options[active]);
    }
  }
  return (
    <>
      <button
        ref={button}
        className="header-search text-action"
        aria-label="Meklēt uzņēmumu"
        onClick={(event) => openFrom(event.currentTarget)}
      >
        <Search size={17} />
        <span>Meklēt</span>
      </button>
      <dialog
        ref={dialog}
        className="centrs-dialog site-search-dialog"
        aria-labelledby="site-search-title"
        onCancel={close}
        onClose={onClosed}
      >
        <div className="section-title">
          <h2 id="site-search-title">Meklēt uzņēmumu</h2>
          <button
            className="text-action"
            aria-label="Aizvērt meklēšanu"
            onClick={close}
          >
            <X size={20} />
          </button>
        </div>
        {open && (
          <>
            <label className="preview-search">
              <Search size={18} />
              <input
                ref={input}
                autoFocus
                role="combobox"
                aria-expanded={options.length > 0}
                aria-controls="site-search-results"
                aria-activedescendant={
                  options[active] ? optionId(options[active]) : undefined
                }
                aria-autocomplete="list"
                aria-label="Nosaukums vai reģistrācijas numurs"
                placeholder="Nosaukums vai reģistrācijas numurs"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                autoComplete="off"
                onKeyDown={onKeyDown}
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
                    input.current?.focus({ preventScroll: true });
                  }}
                >
                  Notīrīt vēsturi
                </button>
              </div>
            )}
            <div className="preview-results" aria-live="polite">
              {loading ? (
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
                  <SearchOption
                    key={item.id}
                    id={optionId(item.id)}
                    name={item.name}
                    selected={active === index}
                    onHover={() => setActive(index)}
                    onChoose={() => choose(item.id)}
                  >
                    {item.id} · skatīts <RecentViewTime item={item} now={now} />
                  </SearchOption>
                ))}
                {items.map((company, index) => (
                  <SearchOption
                    key={company.registration_number}
                    id={optionId(company.registration_number)}
                    name={company.name}
                    selected={active === index}
                    onHover={() => setActive(index)}
                    onChoose={() => choose(company.registration_number)}
                  >
                    {company.registration_number} ·{" "}
                    {statusLabel(company.status)}
                    {similar && " · līdzīgs nosaukums"}
                  </SearchOption>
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

function SearchOption({
  id,
  name,
  selected,
  onHover,
  onChoose,
  children,
}: {
  id: string;
  name: string;
  selected: boolean;
  onHover: () => void;
  onChoose: () => void;
  children: ReactNode;
}) {
  return (
    <button
      role="option"
      id={id}
      aria-selected={selected}
      onMouseEnter={onHover}
      onClick={onChoose}
    >
      <strong>{name}</strong>
      <span>{children}</span>
    </button>
  );
}
