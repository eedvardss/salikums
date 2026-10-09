"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams, useRouter } from "next/navigation";
import { Search, ArrowRight, LoaderCircle } from "lucide-react";
import Select from "./select";
import ScrollResults from "./scroll-results";
import { money, number } from "@/lib/format";
import {
  fundingRoles,
  fundingPrograms,
  roleLabels,
  sourceEntityName,
  type FundingResults,
} from "@/lib/funding";
import SourceEntity from "./source-entity";
import ProjectsHeader from "./projects-header";
import { queryOffset, usePagedResults } from "./use-paged-results";
const MAX_OFFSET = 10000;

function FundingList({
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
            <Link href={`/projects/${p.id}`} className="funding-project-name">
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
              ) : p.recipient_source ? (
                <SourceEntity entity={p.recipient_source} />
              ) : null}
              {!company && data.matched_company && p.roles?.length ? (
                <span className="funding-role">
                  {data.matched_company.name} ·{" "}
                  {p.roles.map((r) => fundingRoles[r]).join(" · ")}
                </span>
              ) : !company && data.matched_source_entity && p.roles?.length ? (
                <span className="funding-role">
                  {sourceEntityName(data.matched_source_entity)} ·{" "}
                  {roleLabels(p.roles)}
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
  const [role, setRole] = useState("all");
  const { data, busy, error, stale, hasMore, capped, loadMore } =
    usePagedResults<FundingResults>({
      endpoint: "/api/v1/funding",
      query: `company=${company}&role=${role === "all" ? "" : role}`,
      limit: 10,
      maxOffset: MAX_OFFSET,
      errorMessage: "Neizdevās ielādēt projektus.",
    });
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
          onValueChange={setRole}
        />
      </div>
      <div className="funding-list-label">
        Projekts <span>ES finansējums projektam</span>
      </div>
      <ScrollResults
        label="Uzņēmuma finansējuma projekti"
        hasMore={hasMore}
        loading={busy}
        error={error}
        onLoadMore={loadMore}
        resetKey={role}
      >
        <div
          style={{ visibility: stale ? "hidden" : undefined }}
          aria-hidden={stale || undefined}
          inert={stale || undefined}
        >
          {data && <FundingList data={data} company />}
          {data && !data.items.length && !busy && (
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
  const [q, setQ] = useState(params.get("q") || "");
  useEffect(() => setQ(new URLSearchParams(query).get("q") || ""), [query]);
  const offset = queryOffset(query, MAX_OFFSET);
  const {
    data,
    busy: loading,
    error,
    stale,
    hasMore,
    capped,
    loadMore,
  } = usePagedResults<FundingResults>({
    endpoint: "/api/v1/funding",
    query,
    startOffset: offset,
    maxOffset: MAX_OFFSET,
    errorMessage: "Finansējuma dati šobrīd nav pieejami.",
  });
  function update(key: string, value: string) {
    const p = new URLSearchParams(query);
    value ? p.set(key, value) : p.delete(key);
    if (key !== "offset") p.delete("offset");
    router.push("/projects" + (p.size ? "?" + p : ""), { scroll: false });
  }
  return (
    <main id="main" className="browse-page">
      <ProjectsHeader view="overview" />
      <form
        className="browse-controls"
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
          <button type="submit" aria-label="Meklēt projektus">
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
          <Link href="/projects" className="text-button" scroll={false}>
            Notīrīt
          </Link>
        )}
      </div>
      <ScrollResults
        label="Finansējuma meklēšanas rezultāti"
        initialLoading={!data}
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
                  {offset > 0 && (
                    <p className="funding-context-note">
                      Rezultāti sākot no {number(offset + 1)}. ieraksta.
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
          Kas tiek īstenots, kas to dara un kā izlietots ES finansējums. CFLA
          projektu kopija aptver ES fondus 2014–2020, 2021–2027 un Atveseļošanas
          fondu.{" "}
          {data?.unlinked_available
            ? "Šeit redzami projekti ar vismaz vienu saņēmēju, partneri vai izpildītāju, ko avots identificē ar organizācijas reģistrācijas numuru. Uzņēmumi sasaistīti ar mūsu uzņēmumu reģistra kopiju tikai pēc šī numura; iestādes un citas organizācijas bez UR ieraksta parādītas kā publicētas, bez uzņēmuma profila saites."
            : "Šeit redzami projekti ar vismaz vienu mūsu uzņēmumu reģistra kopijā identificētu saņēmēju, partneri vai izpildītāju."}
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
