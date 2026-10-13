"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams, useRouter } from "next/navigation";
import { ArrowRight, ArrowUpRight } from "lucide-react";
import ScrollResults from "./scroll-results";
import { money, number, plural } from "@/lib/format";
import {
  fundingRoles,
  fundingPrograms,
  roleLabels,
  sourceEntityName,
  type FundingResults,
} from "@/lib/funding";
import { useFetched } from "./company-tab-ui";
import ledger from "./ledger.module.css";
import SourceEntity from "./source-entity";
import ProjectsHeader from "./projects-header";
import FundingOverview, { type FundingOverviewData } from "./funding-overview";
import {
  Facet,
  RailLinks,
  RailSearch,
  SectionLayout,
  sectionStyles as s,
} from "./section-ui";
import { queryOffset, usePagedResults } from "./use-paged-results";
const MAX_OFFSET = 10000;

function FundingList({ data }: { data: FundingResults }) {
  return (
    <ul className={s.ledger}>
      {data.items.map((p) => (
        <li key={p.id} className={`${ledger.row} ${ledger.noWhen}`}>
          <div className={ledger.what}>
            <Link href={`/projects/${p.id}`} className={ledger.title}>
              {p.name}
              <ArrowRight size={13} aria-hidden="true" />
            </Link>
            <div className={ledger.meta}>
              {p.recipient ? (
                <Link href={`/company/${p.recipient.registration_number}`}>
                  {p.recipient.name}
                </Link>
              ) : p.recipient_source ? (
                <SourceEntity entity={p.recipient_source} />
              ) : null}
              {data.matched_company && p.roles?.length ? (
                <span className={ledger.area}>
                  {data.matched_company.name} ·{" "}
                  {p.roles.map((r) => fundingRoles[r]).join(" · ")}
                </span>
              ) : data.matched_source_entity && p.roles?.length ? (
                <span className={ledger.area}>
                  {sourceEntityName(data.matched_source_entity)} ·{" "}
                  {roleLabels(p.roles)}
                </span>
              ) : null}
              <span className={ledger.quiet}>{p.program_label}</span>
              {p.status && <span className={ledger.quiet}>{p.status}</span>}
            </div>
          </div>
          <div className={ledger.value}>
            {money(p.eu_funding, "EUR")}
            <small>ES finansējums</small>
          </div>
        </li>
      ))}
    </ul>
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
  const overview = useFetched<FundingOverviewData>(
    "/api/v1/funding/overview",
    "Projektu pārskatu neizdevās ielādēt.",
  ).data;
  function update(key: string, value: string) {
    const p = new URLSearchParams(query);
    value ? p.set(key, value) : p.delete(key);
    if (key !== "offset") p.delete("offset");
    router.push("/projects" + (p.size ? "?" + p : ""), { scroll: false });
  }
  const program = params.get("program") || "all";
  const programCounts = new Map(
    (overview?.programs || []).map((p) => [p.program, p.projects]),
  );
  const rail = (
    <>
      <RailSearch
        label="Meklēt projektu vai uzņēmumu"
        placeholder="Projekts, uzņēmums, numurs"
        value={q}
        onChange={setQ}
        onSubmit={() => update("q", q.trim())}
        submitLabel="Meklēt projektus"
      />
      <Facet
        title="Programma"
        value={program}
        onChange={(v) => update("program", v === "all" ? "" : v)}
        options={fundingPrograms.map((p) => ({
          value: p.value,
          label:
            p.value === "all"
              ? "Visas programmas"
              : p.value === "af"
                ? p.label
                : `ES fondi ${p.label}`,
          count:
            p.value === "all"
              ? overview
                ? [...programCounts.values()].reduce((a, b) => a + b, 0)
                : null
              : (programCounts.get(p.value) ?? null),
        }))}
      />
      <RailLinks>
        <Link href="/projects/opportunities">
          Plānotie iepirkumi <ArrowRight size={13} aria-hidden="true" />
        </Link>
        <a
          href="https://www.cfla.gov.lv/lv/2021-2027-programmas"
          target="_blank"
          rel="noreferrer"
        >
          Finansējuma konkursi CFLA{" "}
          <ArrowUpRight size={13} aria-hidden="true" />
        </a>
      </RailLinks>
    </>
  );
  return (
    <main id="main" className={`browse-page ${s.shell}`}>
      <ProjectsHeader view="overview" />
      <SectionLayout rail={rail}>
        {!query && overview?.available && <FundingOverview data={overview} />}
        {query ? (
          <p className={s.summary} aria-live="polite">
            {data && !stale ? (
              <>
                {number(data.total)}{" "}
                {plural(data.total, "projekts", "projekti")}.{" "}
                <span>
                  {data.matched_company
                    ? `Kur ${data.matched_company.name} ir saņēmējs, partneris vai izpildītājs.`
                    : "Atbilst atlasei."}
                </span>
              </>
            ) : (
              <span>
                {error ? "Dati šobrīd nav pieejami." : "Meklē projektus…"}
              </span>
            )}
          </p>
        ) : (
          <h2 className={s.sectionTitle}>
            Visi projekti
            <span>{data ? number(data.total) : ""}</span>
          </h2>
        )}
        {query && (
          <p className={s.status} role="status">
            {stale && loading ? "Meklē…" : ""}
            <button
              type="button"
              onClick={() => router.push("/projects", { scroll: false })}
            >
              Notīrīt atlasi
            </button>
          </p>
        )}
        <ScrollResults
          flow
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
            {data &&
              (!data.items.length ? (
                <p className={s.empty}>
                  Projekti nav atrasti. Mēģini citu nosaukumu vai programmu.
                </p>
              ) : (
                <>
                  {offset > 0 && (
                    <p className={s.status}>
                      Rezultāti sākot no {number(offset + 1)}. ieraksta.
                    </p>
                  )}
                  <FundingList data={data} />
                </>
              ))}
            {capped && (
              <p className={s.empty}>
                Sasniegts atlases ielādes limits. Sašaurini meklējumu vai
                programmu, lai apskatītu pārējos projektus.
              </p>
            )}
          </div>
        </ScrollResults>
        <details className={s.sources}>
          <summary>Par datiem</summary>
          <p>
            Kas tiek īstenots, kas to dara un kā izlietots ES finansējums. CFLA
            projektu kopija aptver ES fondus 2014–2020, 2021–2027 un
            Atveseļošanas fondu.{" "}
            {data?.unlinked_available
              ? "Šeit redzami projekti ar vismaz vienu saņēmēju, partneri vai izpildītāju, ko avots identificē ar organizācijas reģistrācijas numuru. Uzņēmumi sasaistīti ar mūsu uzņēmumu reģistra kopiju tikai pēc šī numura; iestādes un citas organizācijas bez UR ieraksta parādītas kā publicētas, bez uzņēmuma profila saites."
              : "Šeit redzami projekti ar vismaz vienu mūsu uzņēmumu reģistra kopijā identificētu saņēmēju, partneri vai izpildītāju."}
          </p>
          <p>
            Piešķirtais ES līdzfinansējums, projekta kopējās izmaksas un
            maksājumi ir atšķirīgi rādītāji. Datu un avotu datumi pieejami katrā
            projektā.
          </p>
          <p>
            Šis ir piešķirtā finansējuma katalogs; tas neuzrāda atvērtus
            pieteikšanās konkursus.
          </p>
        </details>
      </SectionLayout>
    </main>
  );
}
