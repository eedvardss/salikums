"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams, useRouter } from "next/navigation";
import { Search, ArrowRight, LoaderCircle } from "lucide-react";
import Select from "./select";
import ScrollResults from "./scroll-results";
import { money, number } from "@/lib/format";
import { FundingResults, fundingRoles, fundingPrograms } from "@/lib/funding";
import entryStyles from "./feature-entry-points.module.css";
const MAX_OFFSET = 10000;
function startingOffset(query: string) {
  const value = Number(new URLSearchParams(query).get("offset") || 0);
  return Number.isInteger(value) ? Math.max(0, Math.min(MAX_OFFSET, value)) : 0;
}

export function FundingList({
  data,
  company = false,
}: {
  data: FundingResults;
  company?: boolean;
}) {
  return (
    <ul className="funding-list">
      {data.items.map((p) => (
        <li key={p.id}>
          <div className="funding-row-main">
            <Link href={`/funding/${p.id}`} className="funding-project-name">
              {p.name}
              <ArrowRight size={16} />
            </Link>
            <div className="funding-row-meta">
              {company && p.roles?.length ? (
                <span className="funding-role">
                  {p.roles.map((r) => fundingRoles[r]).join(" · ")}
                </span>
              ) : p.recipient ? (
                <Link href={`/company/${p.recipient.registration_number}`}>
                  {p.recipient.name}
                </Link>
              ) : null}
              {!company && data.matched_company && p.roles?.length ? (
                <span className="funding-role">
                  {data.matched_company.name} ·{" "}
                  {p.roles.map((r) => fundingRoles[r]).join(" · ")}
                </span>
              ) : null}
              <span>{p.program_label}</span>
              {p.status && <span>{p.status}</span>}
            </div>
          </div>
          <div className="funding-row-amount">
            <strong>{money(p.eu_funding, "EUR")}</strong>
            {!company && <span>ES finansējums projektam</span>}
          </div>
        </li>
      ))}
    </ul>
  );
}
export function CompanyFunding({ company }: { company: string }) {
  return <CompanyFundingResults key={company} company={company} />;
}
function CompanyFundingResults({ company }: { company: string }) {
  const [data, setData] = useState<FundingResults | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [offset, setOffset] = useState(0);
  const [role, setRole] = useState("all");
  const [retry, setRetry] = useState(0);
  const [resolvedKey, setResolvedKey] = useState("");
  const selectionKey = `${company}:${role}`;
  const stale = resolvedKey !== selectionKey;
  useEffect(() => {
    const abort = new AbortController();
    setLoading(true);
    setError("");
    fetch(
      `/api/v1/funding?company=${company}&role=${role === "all" ? "" : role}&limit=10&offset=${offset}`,
      { signal: abort.signal },
    )
      .then(async (r) => {
        if (!r.ok) throw Error("Neizdevās ielādēt projektus.");
        return r.json() as Promise<FundingResults>;
      })
      .then((page) => {
        if (abort.signal.aborted) return;
        setData((previous) => ({
          ...page,
          items:
            offset && previous
              ? [
                  ...previous.items,
                  ...page.items.filter(
                    (item) => !previous.items.some((old) => old.id === item.id),
                  ),
                ]
              : page.items,
        }));
        setResolvedKey(selectionKey);
      })
      .catch(() => {
        if (!abort.signal.aborted) setError("Neizdevās ielādēt projektus.");
      })
      .finally(() => {
        if (!abort.signal.aborted) setLoading(false);
      });
    return () => abort.abort();
  }, [company, offset, role, retry, selectionKey]);
  const hasMore =
    !stale &&
    !!data &&
    data.offset + data.limit < data.total &&
    data.offset + data.limit <= MAX_OFFSET;
  const capped =
    !stale &&
    !!data &&
    data.offset + data.limit < data.total &&
    data.offset + data.limit > MAX_OFFSET;
  const loadMore = useCallback(() => {
    if (loading) return;
    setLoading(true);
    if (error) setRetry((value) => value + 1);
    else if (hasMore && data) setOffset(data.offset + data.limit);
  }, [loading, error, hasMore, data]);
  return (
    <div className="company-funding">
      <div className="browse-results-toolbar">
        <span role="status">
          {error && stale
            ? "Projektus neizdevās ielādēt"
            : stale
              ? "Ielādē projektus…"
              : data
                ? `${number(data.total)} projekti`
                : ""}
        </span>
        <Select
          label="Loma projektā"
          value={role}
          options={[
            { value: "all", label: "Visas lomas" },
            ...Object.entries(fundingRoles).map(([value, label]) => ({
              value,
              label,
            })),
          ]}
          onValueChange={(value) => {
            if (value === role) return;
            setLoading(true);
            setRole(value);
            setOffset(0);
          }}
        />
      </div>
      <div className="funding-list-label">
        Projekts <span>ES finansējums projektam</span>
      </div>
      <ScrollResults
        label="Uzņēmuma finansējuma projekti"
        hasMore={hasMore}
        loading={loading}
        error={error}
        onLoadMore={loadMore}
        resetKey={selectionKey}
      >
        <div
          style={{ visibility: stale ? "hidden" : undefined }}
          aria-hidden={stale || undefined}
          inert={stale || undefined}
        >
          {data && <FundingList data={data} company />}
          {data && !data.items.length && !loading && (
            <p className="empty-inline">Šajā lomā projektu nav.</p>
          )}
          {capped && (
            <p className="funding-context-note">
              Sasniegts atlases ielādes limits. Izvēlies konkrētu lomu, lai
              apskatītu pārējos projektus.
            </p>
          )}
        </div>
      </ScrollResults>
      <p className="funding-context-note">
        Summas attiecas uz visu projektu. Izpildītāja līgumi un projekta
        maksājumi pieejami projekta skatā.
      </p>
    </div>
  );
}
export default function FundingSearch() {
  const params = useSearchParams(),
    router = useRouter(),
    query = params.toString();
  const [q, setQ] = useState(params.get("q") || ""),
    [data, setData] = useState<FundingResults | null>(null),
    [loading, setLoading] = useState(true),
    [error, setError] = useState("");
  const [resolvedQuery, setResolvedQuery] = useState<string | null>(null);
  const [more, setMore] = useState(false);
  const [capped, setCapped] = useState(false);
  const request = useRef<AbortController | null>(null);
  const inFlight = useRef(false);
  useEffect(() => setQ(new URLSearchParams(query).get("q") || ""), [query]);
  const loadPage = useCallback(
    async (offset: number, append: boolean) => {
      if (inFlight.current) return;
      const abort = new AbortController();
      request.current = abort;
      inFlight.current = true;
      setLoading(true);
      setError("");
      const pageQuery = new URLSearchParams(query);
      pageQuery.set("limit", "20");
      pageQuery.set("offset", String(offset));
      try {
        const response = await fetch("/api/v1/funding?" + pageQuery, {
          signal: abort.signal,
        });
        if (!response.ok)
          throw new Error("Finansējuma dati šobrīd nav pieejami.");
        const page: FundingResults = await response.json();
        if (abort.signal.aborted || request.current !== abort) return;
        if (append && !page.items.length && offset < page.total)
          throw new Error("Finansējuma dati šobrīd nav pieejami.");
        setData((previous) => {
          const items = append && previous ? [...previous.items] : [];
          const seen = new Set(items.map((item) => item.id));
          for (const item of page.items) {
            if (!seen.has(item.id)) {
              items.push(item);
              seen.add(item.id);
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
            e instanceof Error
              ? e.message
              : "Finansējuma dati šobrīd nav pieejami.",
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
  }, [query, loadPage]);
  function update(key: string, value: string) {
    const p = new URLSearchParams(query);
    value ? p.set(key, value) : p.delete(key);
    if (key !== "offset") p.delete("offset");
    router.push("/funding" + (p.size ? "?" + p : ""), { scroll: false });
  }
  const stale = resolvedQuery !== query;
  const hasMore = !stale && more;
  const loadMore = useCallback(() => {
    if (inFlight.current) return;
    if (error || hasMore) {
      const append = !stale && !!data;
      void loadPage(
        append ? data.offset + data.limit : startingOffset(query),
        append,
      );
    }
  }, [error, hasMore, loadPage, data, query, stale]);
  return (
    <main id="main" className="browse-page">
      <div className={entryStyles.sectionIntro}>
        <h1>Publiskā nauda</h1>
        <p>
          ES finansēti projekti. Atver projektu, lai izsekotu finansējumam,
          maksājumiem un līgumiem.
        </p>
      </div>
      <form
        className="funding-search-form"
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          update("q", q.trim());
        }}
      >
        <div className="discovery-search">
          <Search size={19} />
          <input
            aria-label="Meklēt projektu vai uzņēmumu"
            placeholder="Projekts, uzņēmums vai reģistrācijas numurs"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            maxLength={200}
          />
          <button type="submit" aria-label="Meklēt finansējumu">
            {loading ? (
              <LoaderCircle size={18} className="spin" />
            ) : (
              <ArrowRight size={19} />
            )}
          </button>
        </div>
        <Select
          label="Finansējuma programma"
          value={params.get("program") || "all"}
          options={fundingPrograms}
          onValueChange={(v) => update("program", v === "all" ? "" : v)}
        />
      </form>
      <div className="browse-results-toolbar">
        <p role="status">
          {stale && loading
            ? "Meklē projektus…"
            : !stale && data
              ? `${number(data.total)} projekti · ielādēti ${number(data.items.length)}`
              : ""}
        </p>
        {query && (
          <Link href="/funding" className="text-button" scroll={false}>
            Notīrīt
          </Link>
        )}
      </div>
      <ScrollResults
        label="Finansējuma meklēšanas rezultāti"
        hasMore={hasMore}
        loading={loading}
        error={error}
        onLoadMore={loadMore}
        resetKey={query}
      >
        <div
          style={{ visibility: stale ? "hidden" : undefined }}
          aria-hidden={stale || undefined}
          inert={stale || undefined}
        >
          {data && (
            <div>
              {!data.items.length ? (
                <div className="browse-empty">
                  <h2>Projekti nav atrasti</h2>
                  <p>Mēģini citu nosaukumu vai programmu.</p>
                </div>
              ) : (
                <>
                  {startingOffset(query) > 0 && (
                    <p className="funding-context-note">
                      Rezultāti sākot no {number(startingOffset(query) + 1)}.
                      ieraksta.
                    </p>
                  )}
                  <FundingList data={data} />
                </>
              )}
            </div>
          )}
          {capped && (
            <p className="funding-context-note">
              Sasniegts atlases ielādes limits. Sašaurini meklējumu vai
              programmu, lai apskatītu pārējos projektus.
            </p>
          )}
        </div>
      </ScrollResults>
      <details className="browse-method">
        <summary>Par datiem</summary>
        <p>
          CFLA projektu kopija aptver ES fondus 2014–2020, 2021–2027 un
          Atveseļošanas fondu. Šeit redzami projekti ar vismaz vienu mūsu
          uzņēmumu reģistra kopijā identificētu saņēmēju, partneri vai
          izpildītāju.
        </p>
        <p>
          Piešķirtais ES līdzfinansējums, projekta kopējās izmaksas un maksājumi
          ir atšķirīgi rādītāji. Datu un avotu datumi pieejami katrā projektā.
        </p>
        <p>
          Šis ir piešķirtā finansējuma katalogs; tas neuzrāda atvērtus
          pieteikšanās konkursus.
        </p>
      </details>
    </main>
  );
}
