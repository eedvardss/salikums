"use client";

import { useCallback } from "react";
import Link from "next/link";
import { date, number, plural } from "@shared/lib/format";
import { dayHeading, groupByDay } from "@shared/lib/days";
import type { ProcurementCompany } from "@shared/lib/procurement";
import { DayGroup } from "../ledger/ledger";
import PlanPreview from "../previews/plan-preview";
import ScrollResults from "../scroll-results";
import { usePagedResults } from "@shared/components/use-paged-results";
import { useUrlFilters } from "@shared/components/use-url-filters";
import { useMarkedRow } from "../workbench/marked-row";
import PaneHeader from "../workbench/pane-header";
import { PaneEmpty, PaneNote } from "../workbench/pane-parts";
import PaneSearch from "../workbench/pane-search";
import { RailActions, RailChoice, RailContext } from "../workbench/rail";
import { ProjectSections } from "../workbench/section-links";
import Workbench from "../workbench/workbench";
import { CflaCalls } from "./project-search";
import PlanRow from "./plan-row";

export type Plan = {
  id: string;
  subject: string;
  planned_on: string | null;
  date_state: "upcoming" | "date_passed" | "undated";
  procedure: string | null;
  legal_framework: string | null;
  project_number: string;
  project: {
    id: string;
    name: string;
    recipient: ProcurementCompany | null;
  } | null;
  source_url: string;
  source_row: number;
  match_reason: string | null;
};
type PlanResults = {
  items: Plan[];
  total: number;
  offset: number;
  limit: number;
  has_more: boolean;
  snapshot_at: string;
  source_modified_at: string | null;
  source_url: string;
  coverage_note: string;
  license_id: string;
  as_of: string;
};

const periods = [
  { value: "upcoming", label: "Turpmāk plānotie" },
  { value: "all", label: "Visi plāna ieraksti" },
  { value: "undated", label: "Bez datuma" },
];

const maximumOffset = 10_000;
type PlanFilters = ReturnType<typeof parseFilters>;

function parseFilters(query: string) {
  const params = new URLSearchParams(query);
  const period = params.get("period") || "";
  const company = params.get("company") || "";
  const project = params.get("project") || "";
  return {
    q: (params.get("q") || "").slice(0, 200),
    period: periods.some((option) => option.value === period)
      ? period
      : "upcoming",
    company: /^[0-9]{11}$/.test(company) ? company : "",
    project: /^[a-f0-9]{24}$/.test(project) ? project : "",
  };
}
function serializeFilters(filters: PlanFilters) {
  const params = new URLSearchParams();
  if (filters.q.trim()) params.set("q", filters.q.trim());
  if (filters.period !== "upcoming") params.set("period", filters.period);
  if (filters.company) params.set("company", filters.company);
  if (filters.project) params.set("project", filters.project);
  return params.toString();
}

/** /projects/opportunities: procurements that EU-funded projects plan to announce. */
export default function PlannedProcurements() {
  const { selection, q, pending, edit, apply, reset } = useUrlFilters({
    path: "/projects/opportunities",
    parse: parseFilters,
    serialize: serializeFilters,
  });
  const selectionQuery = serializeFilters(selection);
  const paged = usePagedResults<PlanResults>({
    endpoint: "/api/v1/opportunities",
    query: selectionQuery,
    maxOffset: maximumOffset,
    errorMessage: "Neizdevās ielādēt iepirkumu plānu.",
  });
  const { data, busy, error, stale, capped } = paged;
  const loadMore = useCallback(() => {
    if (!pending) paged.loadMore();
  }, [pending, paged.loadMore]);
  const today = data?.as_of?.slice(0, 10);
  const items = (!stale && data?.items) || [];
  const { marked, rowProps } = useMarkedRow(items.length, selectionQuery);
  return (
    <Workbench
      railLabel="Filtri"
      workLabel="Plāni"
      preview
      side={items[marked] && <PlanPreview item={items[marked]} />}
      rail={
        <>
          <ProjectSections current="opportunities" />
          {(selection.company || selection.project) && (
            <RailContext
              title={selection.company ? "Uzņēmuma projekti" : "Viens projekts"}
              clearLabel="Visi projekti"
              onClear={() => apply({ company: "", project: "" })}
            >
              {selection.company ? (
                <>
                  <Link href={`/company/${selection.company}`}>
                    {selection.company}
                  </Link>{" "}
                  ir saņēmējs vai partneris. Tas nenozīmē atbilstību konkursam.
                </>
              ) : (
                <Link href={`/projects/${selection.project}`}>
                  Atvērt projektu
                </Link>
              )}
            </RailContext>
          )}
          <RailChoice
            title="Plānotais izsludināšanas laiks"
            value={selection.period}
            onChange={(period) => apply({ period })}
            options={periods}
          />
          <CflaCalls />
          <RailActions
            results="Rādīt plānus"
            onClear={
              selectionQuery || q ? () => reset(parseFilters("")) : undefined
            }
          />
        </>
      }
    >
      <PaneSearch
        label="Iepirkuma tēma, projekts vai saņēmējs"
        placeholder="Tēma, projekts, saņēmējs"
        value={q}
        onChange={edit}
        onSubmit={() => apply()}
      />
      <PaneHeader
        title="Plānotie iepirkumi"
        meta={
          data && !stale
            ? `${number(data.total)} ${plural(data.total, "ieraksts", "ieraksti")} ES fondu projektos`
            : error
              ? ""
              : "Ielādē iepirkumu plānu…"
        }
      />
      <ScrollResults
        flow
        label="Plānoto iepirkumu rezultāti"
        initialLoading={!data || stale}
        resetKey={selectionQuery}
        hasMore={!pending && paged.hasMore}
        loading={busy}
        error={error}
        onLoadMore={loadMore}
      >
        {data && !stale && !items.length && (
          <PaneEmpty title="Šajā atlasē plāna ierakstu nav">
            Izmēģini citu tēmu vai periodu.
          </PaneEmpty>
        )}
        {groupByDay(items, (item) => item.planned_on).map((group, index) => (
          <DayGroup
            key={`${group.day}-${index}`}
            heading={
              group.day ? dayHeading(group.day, today) : "Bez plānotā datuma"
            }
            aside={group.day ? "plānots izsludināt" : null}
          >
            {group.items.map((item) => (
              <PlanRow
                item={item}
                key={item.id}
                rowProps={rowProps(items.indexOf(item))}
              />
            ))}
          </DayGroup>
        ))}
        {capped && (
          <PaneNote>
            Sašaurini meklējumu, lai apskatītu pārējos ierakstus.
          </PaneNote>
        )}
      </ScrollResults>
      <PlanDataNote data={data} />
    </Workbench>
  );
}

function PlanDataNote({ data }: { data: PlanResults | null }) {
  return (
    <details className="data-note">
      <summary>Par plānu un avotiem</summary>
      <p>
        Plānotais datums nav piedāvājumu termiņš. Kad iepirkums tiek
        izsludināts, tas parādās{" "}
        <Link href="/procurement/tenders">atvērtajos konkursos</Link>.
      </p>
      <p>
        {data?.coverage_note ||
          "Šeit ir plānotie iepirkumi, nevis pārbaudīti atvērti konkursi. Plānā nav iepirkuma budžeta."}
      </p>
      {data && (
        <p>
          Vietējā kopija: {date(data.snapshot_at)} · CFLA 2021–2027 ·{" "}
          {data.license_id}.{" "}
          <a href={data.source_url} target="_blank" rel="noreferrer">
            Oficiālais plāns
          </a>
        </p>
      )}
    </details>
  );
}
