"use client";
import { useCallback } from "react";
import Link from "next/link";
import { number, plural } from "@shared/lib/format";
import {
  fundingCallsUrl,
  fundingPrograms,
  matchedRoles,
} from "@shared/lib/funding";
import { programmeChoices } from "@shared/lib/funding-overview";
import ProjectsDataText from "@shared/components/projects/projects-data-text";
import { useFundingOverview } from "@shared/components/projects/use-funding-overview";
import { useProjectResults } from "@shared/components/projects/use-project-results";
import ProjectPreview from "../previews/project-preview";
import ScrollResults from "@shared/components/scroll-results";
import { queryOffset } from "@shared/components/use-paged-results";
import { useUrlFilters } from "@shared/components/use-url-filters";
import { useMarkedRow } from "../workbench/marked-row";
import PaneHeader from "../workbench/pane-header";
import { PaneEmpty, PaneNote } from "../workbench/pane-parts";
import PaneSearch from "../workbench/pane-search";
import {
  RailActions,
  RailChoice,
  RailContext,
  RailGroup,
  RailLink,
} from "../workbench/rail";
import { ProjectSections } from "../workbench/section-links";
import Workbench from "../workbench/workbench";
import ProjectRow from "./project-row";

const MAX_OFFSET = 10000;

type ProjectFilters = ReturnType<typeof parseFilters>;

function parseFilters(query: string) {
  const params = new URLSearchParams(query);
  const program = params.get("program") || "all";
  const company = params.get("company") || "";
  const role = params.get("role") || "";
  return {
    q: (params.get("q") || "").slice(0, 200),
    program: fundingPrograms.some((option) => option.value === program)
      ? program
      : "all",
    company: /^[0-9]{11}$/.test(company) ? company : "",
    role: /^(recipient|partner|contractor)$/.test(role) ? role : "",
    offset: queryOffset(query, MAX_OFFSET),
  };
}
function serializeFilters(filters: ProjectFilters) {
  const params = new URLSearchParams();
  if (filters.q.trim()) params.set("q", filters.q.trim());
  if (filters.program !== "all") params.set("program", filters.program);
  if (filters.company) params.set("company", filters.company);
  if (filters.role) params.set("role", filters.role);
  if (filters.offset) params.set("offset", String(filters.offset));
  return params.toString();
}
const noFilters = parseFilters("");

/** EU-funded projects, searched by project, company or number. */
export default function ProjectSearch() {
  const { selection, q, pending, edit, apply, reset } = useUrlFilters({
    path: "/projects",
    parse: parseFilters,
    // Changing any filter starts the results from the first project again.
    serialize: (filters) => serializeFilters({ ...filters, offset: 0 }),
  });
  const query = serializeFilters(selection);
  const paged = useProjectResults(query);
  const { data, busy, error, stale, capped } = paged;
  const loadMore = useCallback(() => {
    if (!pending) paged.loadMore();
  }, [pending, paged.loadMore]);
  const overview = useFundingOverview().data;
  const items = (!stale && data?.items) || [];
  const { marked, rowProps } = useMarkedRow(items.length, query);
  const company = data?.matched_company;
  return (
    <Workbench
      railLabel="Filtri"
      workLabel="Projekti"
      preview
      side={items[marked] && <ProjectPreview id={items[marked].id} />}
      rail={
        <>
          <ProjectSections current="projects" />
          {selection.company && (
            <RailContext
              title="Uzņēmums"
              clearLabel="Visi projekti"
              onClear={() => apply({ company: "", role: "" })}
            >
              <Link href={`/company/${selection.company}`}>
                {company?.name || selection.company}
              </Link>{" "}
              ir saņēmējs, partneris vai izpildītājs.
            </RailContext>
          )}
          <RailChoice
            title="Programma"
            value={selection.program}
            onChange={(program) => apply({ program })}
            options={programmeChoices(overview)}
          />
          <CflaCalls />
          <RailActions
            results="Rādīt projektus"
            onClear={query || q ? () => reset(noFilters) : undefined}
          />
        </>
      }
    >
      <PaneSearch
        label="Meklēt projektu vai uzņēmumu"
        placeholder="Projekts, uzņēmums, numurs"
        value={q}
        onChange={edit}
        onSubmit={() => apply()}
      />
      <PaneHeader
        title="ES fondu projekti"
        meta={
          data && !stale
            ? `${number(data.total)} ${plural(data.total, "projekts", "projekti")}`
            : error
              ? ""
              : "Meklē projektus…"
        }
      />
      {company && !selection.company && !stale && (
        <PaneNote>
          Projekti, kur {company.name} ir saņēmējs, partneris vai izpildītājs.
        </PaneNote>
      )}
      <ScrollResults
        flow
        label="Finansējuma meklēšanas rezultāti"
        initialLoading={!data || stale}
        hasMore={!pending && paged.hasMore}
        loading={busy}
        error={error}
        onLoadMore={loadMore}
        resetKey={query}
      >
        {data && !stale && !items.length && (
          <PaneEmpty title="Projekti nav atrasti">
            Mēģini citu nosaukumu vai programmu.
          </PaneEmpty>
        )}
        {selection.offset > 0 && items.length > 0 && (
          <PaneNote>
            Rezultāti sākot no {number(selection.offset + 1)}. ieraksta.
          </PaneNote>
        )}
        {data && (
          <ul>
            {items.map((project, index) => (
              <ProjectRow
                key={project.id}
                project={project}
                matched={matchedRoles(data, project)}
                rowProps={rowProps(index)}
              />
            ))}
          </ul>
        )}
        {capped && (
          <PaneNote>
            Sasniegts atlases ielādes limits. Sašaurini meklējumu vai programmu,
            lai apskatītu pārējos projektus.
          </PaneNote>
        )}
      </ScrollResults>
      <ProjectsDataNote unlinkedAvailable={data?.unlinked_available} />
    </Workbench>
  );
}

export function CflaCalls() {
  return (
    <RailGroup title="Pieteikties finansējumam">
      <RailLink href={fundingCallsUrl}>Finansējuma konkursi CFLA</RailLink>
    </RailGroup>
  );
}

function ProjectsDataNote({
  unlinkedAvailable,
}: {
  /** Organisations without a company-register link are imported too. */
  unlinkedAvailable?: boolean;
}) {
  return (
    <details className="data-note">
      <summary>Par datiem</summary>
      <ProjectsDataText unlinkedAvailable={unlinkedAvailable} />
    </details>
  );
}
