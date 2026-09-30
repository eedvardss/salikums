"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams, useRouter } from "next/navigation";
import { Search, ArrowRight, ArrowLeft, LoaderCircle } from "lucide-react";
import Select from "./select";
import { money, number } from "@/lib/format";
import { FundingResults, fundingRoles, fundingPrograms } from "@/lib/funding";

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
            <span>ES finansējums projektam</span>
          </div>
        </li>
      ))}
    </ul>
  );
}
export function CompanyFunding({ company }: { company: string }) {
  const [data, setData] = useState<FundingResults | null>(null),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(true),
    [offset, setOffset] = useState(0),
    [role, setRole] = useState("all"),
    [retry, setRetry] = useState(0);
  useEffect(() => {
    const a = new AbortController();
    setLoading(true);
    setError("");
    fetch(
      `/api/v1/funding?company=${company}&role=${role === "all" ? "" : role}&limit=10&offset=${offset}`,
      { signal: a.signal },
    )
      .then(async (r) => {
        if (!r.ok) throw Error("Neizdevās ielādēt projektus.");
        return r.json();
      })
      .then((d) => {
        if (!a.signal.aborted) setData(d);
      })
      .catch((e) => {
        if (!a.signal.aborted) setError(e.message);
      })
      .finally(() => {
        if (!a.signal.aborted) setLoading(false);
      });
    return () => a.abort();
  }, [company, offset, role, retry]);
  return (
    <div className="company-funding">
      <div className="browse-results-toolbar">
        <span role="status">
          {loading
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
          onValueChange={(v) => {
            setRole(v);
            setOffset(0);
          }}
        />
      </div>
      {error ? (
        <p role="alert">
          {error}{" "}
          <button
            className="text-button"
            onClick={() => setRetry((r) => r + 1)}
          >
            Mēģināt vēlreiz
          </button>
        </p>
      ) : (
        data && (
          <>
            <FundingList data={data} company />
            {!data.items.length && !loading && (
              <p className="browse-empty">Šajā lomā projektu nav.</p>
            )}
            {data.total > 10 && (
              <div className="browse-pagination">
                <button
                  disabled={!offset || loading}
                  onClick={() => setOffset((v) => Math.max(0, v - 10))}
                >
                  Iepriekšējie
                </button>
                <span>
                  {offset + 1}–{Math.min(offset + 10, data.total)} /{" "}
                  {number(data.total)}
                </span>
                <button
                  disabled={offset + 10 >= data.total || loading}
                  onClick={() => setOffset((v) => v + 10)}
                >
                  Nākamie
                </button>
              </div>
            )}
            <p className="funding-context-note">
              Summas attiecas uz visu projektu. Izpildītāja līgumi un projekta
              maksājumi pieejami projekta skatā.
            </p>
          </>
        )
      )}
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
    [error, setError] = useState(""),
    [retry, setRetry] = useState(0);
  useEffect(() => setQ(params.get("q") || ""), [params]);
  useEffect(() => {
    const a = new AbortController();
    setLoading(true);
    setError("");
    fetch("/api/v1/funding?" + query, { signal: a.signal })
      .then(async (r) => {
        if (!r.ok) throw Error("Finansējuma dati šobrīd nav pieejami.");
        return r.json();
      })
      .then((d) => {
        if (!a.signal.aborted) setData(d);
      })
      .catch((e) => {
        if (!a.signal.aborted) setError(e.message);
      })
      .finally(() => {
        if (!a.signal.aborted) setLoading(false);
      });
    return () => a.abort();
  }, [query, retry]);
  function update(key: string, value: string) {
    const p = new URLSearchParams(query);
    value ? p.set(key, value) : p.delete(key);
    if (key !== "offset") p.delete("offset");
    router.push("/funding" + (p.size ? "?" + p : ""), { scroll: false });
  }
  return (
    <main id="main" className="browse-page">
      <div className="browse-heading">
        <h1>Finansējums</h1>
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
          {loading
            ? "Meklē projektus…"
            : data
              ? `${number(data.total)} projekti`
              : ""}
        </p>
        {query && (
          <Link href="/funding" className="text-button" scroll={false}>
            Notīrīt
          </Link>
        )}
      </div>
      {error ? (
        <div className="browse-empty" role="alert">
          <p>{error}</p>
          <button
            className="text-button"
            onClick={() => setRetry((r) => r + 1)}
          >
            Mēģināt vēlreiz
          </button>
        </div>
      ) : (
        data && (
          <div aria-busy={loading} className={loading ? "loading-results" : ""}>
            {!data.items.length ? (
              <div className="browse-empty">
                <h2>Projekti nav atrasti</h2>
                <p>Mēģini citu nosaukumu vai programmu.</p>
              </div>
            ) : (
              <>
                <FundingList data={data} />
                <div className="browse-pagination">
                  <button
                    disabled={!data.offset || loading}
                    onClick={() =>
                      update(
                        "offset",
                        String(Math.max(0, data.offset - data.limit)),
                      )
                    }
                  >
                    <ArrowLeft size={16} />
                    Iepriekšējie
                  </button>
                  <span>
                    {data.offset + 1}–{data.offset + data.items.length} /{" "}
                    {number(data.total)}
                  </span>
                  <button
                    disabled={
                      data.offset + data.items.length >= data.total ||
                      data.offset >= 10000 ||
                      loading
                    }
                    onClick={() =>
                      update("offset", String(data.offset + data.limit))
                    }
                  >
                    Nākamie
                    <ArrowRight size={16} />
                  </button>
                </div>
              </>
            )}
          </div>
        )
      )}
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
