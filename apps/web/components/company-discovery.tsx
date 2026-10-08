"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { CompanyIcon } from "./company-web";
import type { WebPresence } from "@/lib/types";
import BrowseHeader from "./browse-header";
import { useSearchParams } from "next/navigation";
import {
  ArrowRight,
  ArrowLeftRight,
  Search,
  SlidersHorizontal,
  ChevronDown,
} from "lucide-react";
import Select from "./select";
import ScrollResults from "./scroll-results";
import IndustryPicker, { type IndustryOption } from "./industry-picker";
import LocationPicker from "./location-picker";
import { money, number, date } from "@/lib/format";
import {
  type WagePoint,
  wagePeriod,
  wageValue,
  wageChange,
  wageUnavailable,
} from "@/lib/wages";
import styles from "./company-discovery-wages.module.css";
import { discoverySignals } from "@/lib/discovery-signals";

function WageSnapshot({ point }: { point: WagePoint | null }) {
  const change = wageChange(point);
  const changeTitle = point?.change_from
    ? `Pret ${wagePeriod(point.change_from)}: ${point.change_amount_eur != null ? `${point.change_amount_eur > 0 ? "+" : ""}${number(point.change_amount_eur)} EUR/mēn.` : ""}${point.change_percent != null ? ` (${change})` : ""}`
    : "";
  return (
    <span
      className={styles.salary}
      title={
        wageUnavailable(point) ||
        `Aplēstā mēneša bruto alga pēc VID datiem. ${changeTitle}`
      }
    >
      <span className={styles.value}>
        <span>{wageValue(point)}</span>
        {change && (
          <span className={styles.change} aria-label={changeTitle}>
            {change}
          </span>
        )}
      </span>
      {point && (
        <span className={styles.period}>{wagePeriod(point.period)}</span>
      )}
    </span>
  );
}

type Options = {
  years: number[];
  default_year: number | null;
  industries: IndustryOption[];
  industry_classification: string;
  industry_source_url: string;
  places: { municipality: string; count: number }[];
  snapshot_at: string;
};
type Result = {
  items: {
    web_presence?: WebPresence | null;
    registration_number: string;
    name: string;
    address: string | null;
    industry: string | null;
    status: string;
    turnover: number | null;
    employees: number | null;
    wage_estimate: WagePoint | null;
  }[];
  total: number;
  year: number;
  limit: number;
  offset: number;
  snapshot_at: string;
};
const fields = [
  "q",
  "location",
  "industry",
  "year",
  "turnover_min",
  "turnover_max",
  "employees_min",
  "employees_max",
  "status",
  "sort",
] as const;
// Older saved links may still request alphabetical sorting.
const supportedQuery = (query: string) => {
  const next = new URLSearchParams(query);
  for (const key of discoverySignals) {
    if (next.has(key)) next.delete("offset");
    next.delete(key);
  }
  const sort = next.get("sort");
  if (sort !== null && !["turnover", "employees", "wage"].includes(sort)) {
    next.delete("sort");
    next.delete("offset");
  }
  return next.toString();
};
const initial = (params: URLSearchParams) =>
  Object.fromEntries(
    fields.map((k) => [
      k,
      (k === "sort"
        ? ["employees", "wage"].includes(params.get(k) || "")
          ? params.get(k)
          : "turnover"
        : params.get(k)) ||
        ({ status: "active", sort: "turnover" } as Record<string, string>)[k] ||
        "",
    ]),
  ) as Record<(typeof fields)[number], string>;
const invalidRange = (draft: ReturnType<typeof initial>) =>
  (draft.turnover_min !== "" &&
    draft.turnover_max !== "" &&
    Number(draft.turnover_min) > Number(draft.turnover_max)) ||
  (draft.employees_min !== "" &&
    draft.employees_max !== "" &&
    Number(draft.employees_min) > Number(draft.employees_max));
const MAX_OFFSET = 10000;
function startingOffset(query: string) {
  const value = Number(new URLSearchParams(query).get("offset") || 0);
  return Number.isInteger(value) ? Math.max(0, Math.min(MAX_OFFSET, value)) : 0;
}

export default function CompanyDiscovery() {
  const params = useSearchParams();
  const rowSurface = useRef<HTMLDivElement>(null);
  const [rowHighlight, setRowHighlight] = useState<{
    top: number;
    height: number;
  } | null>(null);
  function highlightRow(row: HTMLTableRowElement) {
    const surface = rowSurface.current;
    if (!surface) return;
    const rect = row.getBoundingClientRect();
    setRowHighlight({
      top: rect.top - surface.getBoundingClientRect().top,
      height: rect.height,
    });
  }

  const [draft, setDraft] = useState(() =>
    initial(new URLSearchParams(params.toString())),
  );
  const [pickerReset, setPickerReset] = useState(0);
  const [filtersOpen, setFiltersOpen] = useState(() =>
    fields.some((key) => key !== "q" && key !== "sort" && params.has(key)),
  );
  const draftRef = useRef(draft);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const ownQuery = useRef<string | null>(null);
  const form = useRef<HTMLFormElement>(null);
  const [optionsError, setOptionsError] = useState("");
  const [options, setOptions] = useState<Options | null>(null),
    [data, setData] = useState<Result | null>(null),
    [loading, setLoading] = useState(true),
    [error, setError] = useState(""),
    [retry, setRetry] = useState(0);
  const [resolvedQuery, setResolvedQuery] = useState<string | null>(null);
  const [more, setMore] = useState(false);
  const [capped, setCapped] = useState(false);
  const request = useRef<AbortController | null>(null);
  const inFlight = useRef(false);
  const rawQuery = params.toString();
  const query = supportedQuery(rawQuery);
  useEffect(() => setRowHighlight(null), [query]);
  useEffect(() => {
    if (rawQuery !== query)
      window.history.replaceState(
        null,
        "",
        "/companies" + (query ? "?" + query : ""),
      );
  }, [rawQuery, query]);
  useEffect(() => {
    if (ownQuery.current === query) {
      ownQuery.current = null;
      return;
    }
    if (timer.current) clearTimeout(timer.current);
    draftRef.current = initial(new URLSearchParams(query));
    setDraft(draftRef.current);
    setPickerReset((version) => version + 1);
  }, [query]);
  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
    },
    [],
  );
  useEffect(() => {
    const abort = new AbortController();
    setOptionsError("");
    fetch("/api/v1/discovery/options", { signal: abort.signal })
      .then(async (response) => {
        if (!response.ok)
          throw new Error("Neizdevās ielādēt filtrus. Mēģini vēlreiz.");
        const options = await response.json();
        if (!abort.signal.aborted) setOptions(options);
      })
      .catch((error) => {
        if (!abort.signal.aborted) setOptionsError(error.message);
      });
    return () => abort.abort();
  }, [retry]);
  const loadPage = useCallback(
    async (offset: number, append: boolean) => {
      if (inFlight.current) return;
      const abort = new AbortController();
      request.current = abort;
      inFlight.current = true;
      setLoading(true);
      setError("");
      const pageQuery = new URLSearchParams(query);
      pageQuery.set("limit", "25");
      pageQuery.set("offset", String(offset));
      try {
        const response = await fetch(`/api/v1/discovery?${pageQuery}`, {
          signal: abort.signal,
        });
        if (!response.ok)
          throw new Error(
            response.status === 422
              ? "Pārbaudi ievadītos filtrus un diapazonus."
              : "Neizdevās ielādēt uzņēmumus. Mēģini vēlreiz.",
          );
        const page: Result = await response.json();
        if (abort.signal.aborted || request.current !== abort) return;
        if (append && !page.items.length && offset < page.total)
          throw new Error(
            "Neizdevās ielādēt nākamos uzņēmumus. Mēģini vēlreiz.",
          );
        setData((previous) => {
          const items = append && previous ? [...previous.items] : [];
          const seen = new Set(items.map((item) => item.registration_number));
          for (const item of page.items) {
            if (!seen.has(item.registration_number)) {
              items.push(item);
              seen.add(item.registration_number);
            }
          }
          return { ...page, items };
        });
        const next = page.offset + page.limit;
        const remaining = page.items.length > 0 && next < page.total;
        setMore(remaining && next <= MAX_OFFSET);
        setCapped(remaining && next > MAX_OFFSET);
        setResolvedQuery(query);
      } catch (e) {
        if (!abort.signal.aborted && request.current === abort)
          setError(
            e instanceof Error ? e.message : "Neizdevās ielādēt uzņēmumus.",
          );
      } finally {
        if (!abort.signal.aborted && request.current === abort) {
          inFlight.current = false;
          setLoading(false);
        }
      }
    },
    [query],
  );
  useEffect(() => {
    setResolvedQuery(null);
    setMore(false);
    setCapped(false);
    void loadPage(startingOffset(query), false);
    return () => {
      request.current?.abort();
      inFlight.current = false;
    };
  }, [query, retry, loadPage]);
  function apply(values = draftRef.current) {
    if (timer.current) clearTimeout(timer.current);
    if (invalidRange(values) || !form.current?.checkValidity()) return;
    const next = new URLSearchParams();
    for (const k of fields)
      if (
        values[k] &&
        !(k === "status" && values[k] === "active") &&
        !(k === "sort" && values[k] === "turnover")
      )
        next.set(k, values[k]);
    if (
      next.toString() === new URLSearchParams(window.location.search).toString()
    )
      return;
    ownQuery.current = next.toString();
    // Native history keeps focus and scroll stable and synchronizes useSearchParams.
    window.history.replaceState(
      null,
      "",
      "/companies" + (next.size ? "?" + next : ""),
    );
  }
  function set(key: (typeof fields)[number], value: string, delay = 350) {
    const next = { ...draftRef.current, [key]: value };
    draftRef.current = next;
    setDraft(next);
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => apply(next), delay);
  }
  function clear() {
    if (timer.current) clearTimeout(timer.current);
    const next = initial(new URLSearchParams());
    draftRef.current = next;
    setDraft(next);
    setPickerReset((version) => version + 1);
    ownQuery.current = "";
    window.history.replaceState(null, "", "/companies");
  }
  const invalid = invalidRange(draft);
  const applied = initial(new URLSearchParams(query));
  const pending = fields.some((key) => draft[key] !== applied[key]);
  const hasFilters = fields.some(
    (key) =>
      key !== "q" &&
      key !== "sort" &&
      draft[key] !== initial(new URLSearchParams())[key],
  );
  const stale = resolvedQuery !== query;
  const hasMore = !stale && !pending && !invalid && more;
  const loadMore = useCallback(() => {
    if (inFlight.current || pending || invalid) return;
    if (optionsError) setRetry((value) => value + 1);
    else if (error || hasMore) {
      const append = !stale && !!data;
      void loadPage(
        append ? data.offset + data.limit : startingOffset(query),
        append,
      );
    }
  }, [
    pending,
    invalid,
    optionsError,
    error,
    hasMore,
    loadPage,
    data,
    query,
    stale,
  ]);
  return (
    <main id="main" className="browse-page">
      <BrowseHeader title="Uzņēmumi" />
      <form
        ref={form}
        className="discovery-form"
        data-filters-open={filtersOpen || undefined}
        onSubmit={(e) => {
          e.preventDefault();
          if (!invalid) apply();
        }}
        role="search"
        aria-label="Uzņēmumu atlase"
      >
        <div className="discovery-bar">
          <div className="discovery-search">
            <Search size={19} />
            <input
              aria-label="Nosaukums vai reģistrācijas numurs"
              placeholder="Nosaukums vai reģistrācijas numurs"
              value={draft.q}
              onChange={(e) => set("q", e.target.value)}
              maxLength={200}
            />
          </div>
          <button
            type="button"
            className="filters-toggle"
            aria-expanded={filtersOpen}
            aria-controls="discovery-filter-panel"
            onClick={() => setFiltersOpen((open) => !open)}
          >
            <SlidersHorizontal size={16} aria-hidden="true" />
            Filtri
            {hasFilters && <i aria-label="Aktīvi filtri" />}
          </button>
        </div>
        <div
          id="discovery-filter-panel"
          className="discovery-filter-panel"
          data-open={filtersOpen || undefined}
          inert={!filtersOpen}
        >
          <div>
            <div className="discovery-filters">
              <LocationPicker
                value={draft.location}
                options={options?.places || []}
                onChange={(v) => set("location", v)}
              />
              <IndustryPicker
                key={pickerReset}
                loading={!options}
                value={draft.industry}
                options={options?.industries || []}
                onChange={(v) => set("industry", v)}
              />
              <fieldset>
                <legend>Apgrozījums, EUR</legend>
                <div className="range-inputs">
                  <input
                    aria-label="Apgrozījums no"
                    type="number"
                    min="0"
                    step="any"
                    value={draft.turnover_min}
                    onChange={(e) => set("turnover_min", e.target.value)}
                    placeholder="No"
                  />
                  <span>–</span>
                  <input
                    aria-label="Apgrozījums līdz"
                    type="number"
                    min="0"
                    step="any"
                    value={draft.turnover_max}
                    onChange={(e) => set("turnover_max", e.target.value)}
                    placeholder="Līdz"
                  />
                </div>
              </fieldset>
              <fieldset>
                <legend>Darbinieki</legend>
                <div className="range-inputs">
                  <input
                    aria-label="Darbinieki no"
                    type="number"
                    min="0"
                    step="any"
                    value={draft.employees_min}
                    onChange={(e) => set("employees_min", e.target.value)}
                    placeholder="No"
                  />
                  <span>–</span>
                  <input
                    aria-label="Darbinieki līdz"
                    type="number"
                    min="0"
                    step="any"
                    value={draft.employees_max}
                    onChange={(e) => set("employees_max", e.target.value)}
                    placeholder="Līdz"
                  />
                </div>
              </fieldset>
            </div>
            <div className="discovery-actions">
              {options && (
                <Select
                  label="Pārskata gads"
                  showLabel
                  value={draft.year || String(options.default_year || "")}
                  options={options.years.map((y) => ({
                    value: String(y),
                    label: String(y),
                  }))}
                  onValueChange={(v) => set("year", v, 0)}
                />
              )}
              <Select
                label="Statuss"
                showLabel
                value={draft.status}
                options={[
                  { value: "active", label: "Aktīvie" },
                  { value: "inactive", label: "Neaktīvie" },
                  { value: "all", label: "Visi statusi" },
                ]}
                onValueChange={(v) => set("status", v, 0)}
              />
              {(hasFilters || query) && (
                <button type="button" className="text-button" onClick={clear}>
                  Notīrīt filtrus
                </button>
              )}
            </div>
          </div>
        </div>
        {invalid && (
          <p className="browse-error" role="alert">
            Diapazona sākums pārsniedz beigas.
          </p>
        )}
      </form>
      <div className="browse-results" aria-busy={loading}>
        <div className="browse-results-toolbar company-results-toolbar">
          <p role="status">
            {stale && loading
              ? "Meklē uzņēmumus…"
              : !stale && data
                ? `${number(data.total)} uzņēmumi`
                : ""}
          </p>
          <Select
            label="Kārtot uzņēmumus"
            value={draft.sort}
            options={[
              { value: "turnover", label: "Pēc apgrozījuma" },
              { value: "employees", label: "Pēc darbinieku skaita" },
              { value: "wage", label: "Pēc vidējās algas" },
            ]}
            onValueChange={(v) => set("sort", v, 0)}
          />
        </div>
        <ScrollResults
          label="Uzņēmumu atlases rezultāti"
          initialLoading={!data}
          hasMore={hasMore}
          loading={loading}
          error={error || optionsError}
          onLoadMore={loadMore}
          resetKey={query}
        >
          <div
            style={{ visibility: stale ? "hidden" : undefined }}
            aria-hidden={stale || undefined}
            inert={stale || undefined}
          >
            {data && data.items.length === 0 ? (
              <div className="browse-empty">
                <h2>Nav atbilstošu uzņēmumu</h2>
                <p>Pamēģini plašāku diapazonu vai noņem kādu filtru.</p>
                <button type="button" className="text-button" onClick={clear}>
                  Notīrīt filtrus
                </button>
              </div>
            ) : (
              data && (
                <div>
                  {startingOffset(query) > 0 && (
                    <p className="funding-context-note">
                      Rezultāti sākot no {number(startingOffset(query) + 1)}.
                      ieraksta.
                    </p>
                  )}
                  <div
                    className="company-row-surface"
                    ref={rowSurface}
                    onPointerLeave={() => setRowHighlight(null)}
                    onBlur={(event) => {
                      if (!event.currentTarget.contains(event.relatedTarget))
                        setRowHighlight(null);
                    }}
                  >
                    {rowHighlight && (
                      <span
                        aria-hidden="true"
                        className="company-row-highlight"
                        style={{
                          transform: `translateY(${rowHighlight.top}px)`,
                          height: rowHighlight.height,
                        }}
                      />
                    )}
                    <table
                      role="table"
                      className={`discovery-table ${styles.table}`}
                    >
                      <caption className="sr-only">
                        Uzņēmumi · {data.year}. gada individuālie pārskati EUR;
                        algas aplēse pēc jaunākajiem VID datiem
                      </caption>
                      <thead role="rowgroup">
                        <tr role="row">
                          <th role="columnheader">Uzņēmums</th>
                          <th role="columnheader">Apgrozījums · {data.year}</th>
                          <th role="columnheader">Darbinieki</th>
                          <th role="columnheader">
                            Vid. bruto alga
                            <span className={styles.headingNote}>
                              VID · jaunākie dati
                            </span>
                          </th>
                          <th role="columnheader">
                            <span className="sr-only">Salīdzināt</span>
                          </th>
                        </tr>
                      </thead>
                      <tbody role="rowgroup">
                        {data.items.map((c) => (
                          <tr
                            role="row"
                            key={c.registration_number}
                            onPointerEnter={(event) => {
                              if (event.pointerType !== "touch")
                                highlightRow(event.currentTarget);
                            }}
                            onFocus={(event) =>
                              highlightRow(event.currentTarget)
                            }
                          >
                            <td role="cell">
                              <div className={styles.companyIdentity}>
                                <CompanyIcon presence={c.web_presence} />
                                <div className={styles.companyText}>
                                  <Link
                                    className="discovery-name"
                                    href={`/company/${c.registration_number}`}
                                  >
                                    {c.name}
                                    <ArrowRight size={15} />
                                  </Link>
                                  <p>
                                    {c.address || c.registration_number}
                                    {c.industry ? ` · NACE ${c.industry}` : ""}
                                    {c.status === "inactive"
                                      ? " · Neaktīvs"
                                      : ""}
                                  </p>
                                </div>
                              </div>
                            </td>
                            <td role="cell">
                              <span className={styles.mobileMetricLabel}>
                                Apgrozījums · {data.year}
                              </span>
                              {money(c.turnover, "EUR")}
                              <span className="discovery-mobile-employees">
                                {number(c.employees)} darbinieki
                              </span>
                            </td>
                            <td role="cell">{number(c.employees)}</td>
                            <td role="cell">
                              <span className={styles.mobileMetricLabel}>
                                Bruto alga · VID aplēse
                              </span>
                              <WageSnapshot point={c.wage_estimate ?? null} />
                            </td>
                            <td role="cell">
                              <Link
                                className="compare-discovery"
                                href={`/compare?left=${c.registration_number}`}
                                aria-label={`Salīdzināt ${c.name}`}
                                title="Salīdzināt"
                              >
                                <ArrowLeftRight size={17} />
                              </Link>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )
            )}
            {capped && (
              <p className="funding-context-note">
                Sasniegts atlases ielādes limits. Sašaurini filtrus, lai
                apskatītu pārējos uzņēmumus.
              </p>
            )}
          </div>
        </ScrollResults>
      </div>
      <details className="browse-method company-data-note">
        <summary>
          Par datiem <ChevronDown size={12} aria-hidden="true" />
        </summary>
        <p>
          Finanšu atlase izmanto izvēlētā kalendārā gada individuālos pārskatus
          EUR. Trūkstoši rādītāji netiek aizstāti ar nulli. Atrašanās vieta
          meklē juridiskajā adresē un VID norādītajā teritorijā.
        </p>
        <p>
          Vidējā mēneša bruto alga ir aplēse pēc katra uzņēmuma jaunākā VID
          perioda, kas norādīts pie summas. Tā nav izvēlētā gada pārskata alga.
          Samaksātās VSAOI dala ar vispārējo iemaksu likmi, tā paša perioda VID
          vidējo darbinieku skaitu un mēnešu skaitu. Izmaiņas rāda pret tieši
          iepriekšējo ceturksni vai gadu. Maksājumu nobīdes, īpašas likmes un
          nodarbinātības izmaiņas var ietekmēt aplēsi. Tā nav neto alga vai
          pilnas slodzes algas rādītājs. Aplēsi nerādām, ja darbinieku ir mazāk
          par trim vai dati nav pietiekami. Avots:{" "}
          <a
            href="https://data.gov.lv/dati/dataset/nodoklu-maksataju-taksacijas-ceturksni-samaksato-vid-administreto-nodoklu-kopsummas"
            target="_blank"
            rel="noreferrer"
          >
            VID publiskotie nodokļu maksājumi
          </a>
          .
        </p>
        <p>
          NACE kods saglabāts no jaunākā pieejamā VID gada ieraksta;
          klasifikatora versija avotā nav norādīta. Nosaukumi atlasē ir no{" "}
          <a
            href={
              options?.industry_source_url ||
              "https://data.gov.lv/dati/dataset/nace21"
            }
            target="_blank"
            rel="noreferrer"
          >
            CSP {options?.industry_classification || "NACE 2.1"} vārdnīcas
          </a>
          . Atlase salīdzina avotā norādītos kodus, nepārveidojot to redakciju.
          Var ievadīt arī koda sākumu.
        </p>
        <p>
          Vietējā uzņēmumu datu kopija: {date(options?.snapshot_at)}.{" "}
          <a
            href="https://data.gov.lv/dati/dataset/gada-parskati"
            target="_blank"
            rel="noreferrer"
          >
            UR gada pārskati ↗
          </a>
        </p>
      </details>
    </main>
  );
}
