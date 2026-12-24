"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams, useRouter } from "next/navigation";
import { ArrowRight, ArrowUpRight } from "lucide-react";
import ScrollResults from "./scroll-results";
import { money, number, plural } from "@shared/lib/format";
import {
  fundingRoles,
  fundingPrograms,
  roleLabels,
  sourceEntityName,
  type FundingResults,
} from "@shared/lib/funding";
import { useFetched } from "@design/company-tab-ui";
import ledger from "./ledger.module.css";
import SourceEntity from "@shared/components/source-entity";
import ProjectsHeader from "./projects-header";
import FundingOverview, { type FundingOverviewData } from "./funding-overview";
import {
  Facet,
  RailLinks,
  RailSearch,
  SectionLayout,
  sectionStyles as s,
} from "./section-ui";
import {
  queryOffset,
  usePagedResults,
} from "@shared/components/use-paged-results";

const MAX_OFFSET = 10000;

/** /projects: the EU funding overview and the searchable list of projects. */
export default function FundingSearch() {
  const params = useSearchParams();
  const router = useRouter();
  const query = params.toString();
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
  function update(key: "q" | "program", value: string) {
    const next = new URLSearchParams(query);
    if (value) next.set(key, value);
    else next.delete(key);
    next.delete("offset");
    router.push("/projects" + (next.size ? "?" + next : ""), { scroll: false });
  }
  return (
    <main id="main" className={`browse-page ${s.shell}`}>
      <ProjectsHeader view="overview" />
      <SectionLayout
        rail={
          <FundingRail
            q={q}
            onSearchChange={setQ}
            onSearch={() => update("q", q.trim())}
            program={params.get("program") || "all"}
            onProgramChange={(program) =>
              update("program", program === "all" ? "" : program)
            }
            overview={overview}
          />
        }
      >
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
        <FundingDataNote unlinkedAvailable={data?.unlinked_available} />
      </SectionLayout>
    </main>
  );
}

function FundingRail({
  q,
  onSearchChange,
  onSearch,
  program,
  onProgramChange,
  overview,
}: {
  /** The search text being typed. */
  q: string;
  onSearchChange: (text: string) => void;
  onSearch: () => void;
  program: string;
  onProgramChange: (program: string) => void;
  overview: FundingOverviewData | null;
}) {
  return (
    <>
      <RailSearch
        label="Meklēt projektu vai uzņēmumu"
        placeholder="Projekts, uzņēmums, numurs"
        value={q}
        onChange={onSearchChange}
        onSubmit={onSearch}
        submitLabel="Meklēt projektus"
      />
      <Facet
        title="Programma"
        value={program}
        onChange={onProgramChange}
        options={fundingPrograms.map(({ value, label }) => ({
          value,
          label:
            value === "all" || value === "af" ? label : `ES fondi ${label}`,
          count: projectCount(overview, value),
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
}

/** Projects in a programme, or in all; null while unknown. */
function projectCount(overview: FundingOverviewData | null, program: string) {
  if (!overview) return null;
  const { programs } = overview;
  if (program === "all")
    return programs.reduce((sum, { projects }) => sum + projects, 0);
  return programs.find((item) => item.program === program)?.projects ?? null;
}

function FundingList({ data }: { data: FundingResults }) {
  return (
    <ul className={s.ledger}>
      {data.items.map((project) => (
        <li key={project.id} className={`${ledger.row} ${ledger.noWhen}`}>
          <div className={ledger.what}>
            <Link href={`/projects/${project.id}`} className={ledger.title}>
              {project.name}
              <ArrowRight size={13} aria-hidden="true" />
            </Link>
            <div className={ledger.meta}>
              {project.recipient ? (
                <Link
                  href={`/company/${project.recipient.registration_number}`}
                >
                  {project.recipient.name}
                </Link>
              ) : project.recipient_source ? (
                <SourceEntity entity={project.recipient_source} />
              ) : null}
              {data.matched_company && project.roles?.length ? (
                <span className={ledger.area}>
                  {data.matched_company.name} ·{" "}
                  {project.roles.map((role) => fundingRoles[role]).join(" · ")}
                </span>
              ) : data.matched_source_entity && project.roles?.length ? (
                <span className={ledger.area}>
                  {sourceEntityName(data.matched_source_entity)} ·{" "}
                  {roleLabels(project.roles)}
                </span>
              ) : null}
              <span className={ledger.quiet}>{project.program_label}</span>
              {project.status && (
                <span className={ledger.quiet}>{project.status}</span>
              )}
            </div>
          </div>
          <div className={ledger.value}>
            {money(project.eu_funding, "EUR")}
            <small>ES finansējums</small>
          </div>
        </li>
      ))}
    </ul>
  );
}

function FundingDataNote({
  unlinkedAvailable,
}: {
  /** Organisations without a company-register link are imported too. */
  unlinkedAvailable?: boolean;
}) {
  return (
    <details className={s.sources}>
      <summary>Par datiem</summary>
      <p>
        Kas tiek īstenots, kas to dara un kā izlietots ES finansējums. CFLA
        projektu kopija aptver ES fondus 2014–2020, 2021–2027 un Atveseļošanas
        fondu.{" "}
        {unlinkedAvailable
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
  );
}
