"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams, useRouter } from "next/navigation";
import { ArrowRight, ArrowUpRight } from "lucide-react";
import ScrollResults from "@shared/components/scroll-results";
import { money, number, plural } from "@shared/lib/format";
import {
  fundingCallsUrl,
  matchedRoles,
  type FundingResults,
} from "@shared/lib/funding";
import {
  type FundingOverviewData,
  programmeChoices,
} from "@shared/lib/funding-overview";
import ProjectsDataText from "@shared/components/projects/projects-data-text";
import { useFundingOverview } from "@shared/components/projects/use-funding-overview";
import { useProjectResults } from "@shared/components/projects/use-project-results";
import ledger from "./ledger.module.css";
import SourceEntity from "@shared/components/source-entity";
import ProjectsHeader from "./projects-header";
import FundingOverview from "./funding-overview";
import {
  Facet,
  RailLinks,
  RailSearch,
  SectionLayout,
  sectionStyles as s,
} from "./section-ui";

/** /projects: the EU funding overview and the searchable list of projects. */
export default function FundingSearch() {
  const params = useSearchParams();
  const router = useRouter();
  const query = params.toString();
  const [q, setQ] = useState(params.get("q") || "");
  useEffect(() => setQ(new URLSearchParams(query).get("q") || ""), [query]);
  const {
    data,
    offset,
    busy: loading,
    error,
    stale,
    hasMore,
    capped,
    loadMore,
  } = useProjectResults(query);
  const overview = useFundingOverview().data;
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
        options={programmeChoices(overview)}
      />
      <RailLinks>
        <Link href="/projects/opportunities">
          Plānotie iepirkumi <ArrowRight size={13} aria-hidden="true" />
        </Link>
        <a href={fundingCallsUrl} target="_blank" rel="noreferrer">
          Finansējuma konkursi CFLA{" "}
          <ArrowUpRight size={13} aria-hidden="true" />
        </a>
      </RailLinks>
    </>
  );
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
              <MatchedRole found={matchedRoles(data, project)} />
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

/** The searched company's part in the project. */
function MatchedRole({ found }: { found: ReturnType<typeof matchedRoles> }) {
  if (!found) return null;
  return (
    <span className={ledger.area}>
      {found.name} · {found.roles}
    </span>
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
      <ProjectsDataText unlinkedAvailable={unlinkedAvailable} />
    </details>
  );
}
