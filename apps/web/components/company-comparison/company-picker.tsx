import { useId, useState } from "react";
import { ArrowRight, LoaderCircle, Search } from "lucide-react";
import { statusLabel } from "@shared/lib/format";
import { useCompanySuggestions } from "@shared/components/use-company-suggestions";

/** Finds a company by name or number to put into a comparison column. */
export function CompanyPicker({
  exclude,
  onChoose,
  autoFocus = false,
  label,
}: {
  exclude?: string;
  onChoose: (id: string) => void;
  autoFocus?: boolean;
  label: string;
}) {
  const inputId = useId();
  const [query, setQuery] = useState("");
  const suggestions = useCompanySuggestions(query, 10);
  const items = suggestions.items.filter(
    (company) => company.registration_number !== exclude,
  );
  const { loading, finished } = suggestions;
  return (
    <div className="compare-picker">
      <label className="compare-picker-label" htmlFor={inputId}>
        {label}
      </label>
      <div className="compare-search">
        <Search size={17} />
        <input
          id={inputId}
          autoFocus={autoFocus}
          autoComplete="off"
          spellCheck={false}
          placeholder="Nosaukums vai reģistrācijas numurs"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        {loading && <LoaderCircle size={16} className="spin" />}
      </div>
      <div className="compare-search-status" role="status">
        {loading ? (
          "Meklē uzņēmumus…"
        ) : suggestions.failed ? (
          <>
            Meklēšana neizdevās.{" "}
            <button className="text-button" onClick={suggestions.retry}>
              Mēģināt vēlreiz
            </button>
          </>
        ) : finished && !items.length ? (
          "Nav atrasts cits uzņēmums. Precizē nosaukumu vai reģistrācijas numuru."
        ) : query.length === 1 ? (
          "Ievadi vismaz 2 rakstzīmes."
        ) : (
          ""
        )}
      </div>
      {!!items.length && (
        <ul className="compare-results">
          {items.map((company) => (
            <li key={company.registration_number}>
              <button
                type="button"
                onClick={() => onChoose(company.registration_number)}
              >
                <span>
                  <strong>{company.name}</strong>
                  <small>
                    {company.registration_number} ·{" "}
                    {statusLabel(company.status)}
                  </small>
                </span>
                <ArrowRight size={16} />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
