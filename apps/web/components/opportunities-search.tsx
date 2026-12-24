"use client";

import Link from "next/link";
import { useCallback } from "react";
import { ArrowRight, ArrowUpRight, ChevronDown } from "lucide-react";
import { date, number, plural } from "@shared/lib/format";
import { dayHeading, groupByDay } from "@shared/lib/days";
import type { ProcurementCompany } from "@shared/lib/procurement";
import ledger from "./ledger.module.css";
import ProjectsHeader from "./projects-header";
import ScrollResults from "./scroll-results";
import {
  DayGroup,
  Facet,
  RailContext,
  RailLinks,
  RailSearch,
  SectionLayout,
  sectionStyles as s,
} from "./section-ui";
import { usePagedResults } from "@shared/components/use-paged-results";
import { useUrlFilters } from "@shared/components/use-url-filters";

type Plan = {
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
export default function OpportunitiesSearch() {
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
  const hasMore = !pending && paged.hasMore;
  const loadMore = useCallback(() => {
    if (!pending) paged.loadMore();
  }, [pending, paged.loadMore]);
  const today = data?.as_of?.slice(0, 10);
  const filtered =
    !!q ||
    !!selection.company ||
    !!selection.project ||
    selection.period !== "upcoming";
  return (
    <main id="main" className={`browse-page ${s.shell}`}>
      <ProjectsHeader view="business" />
      <SectionLayout
        rail={
          <PlanRail
            q={q}
            selection={selection}
            onSearch={edit}
            onApply={apply}
          />
        }
      >
        <p className={s.summary} aria-live="polite">
          {data && !stale ? (
            <>
              {number(data.total)}{" "}
              {plural(data.total, "plānots iepirkums", "plānoti iepirkumi")} ES
              fondu projektos.{" "}
              <span>Plānotais datums nav piedāvājumu termiņš.</span>
            </>
          ) : (
            <span>
              {error ? "Dati šobrīd nav pieejami." : "Ielādē iepirkumu plānu…"}
            </span>
          )}
        </p>
        <p className={s.status} role="status">
          {(stale || pending) && busy
            ? "Meklē plāna ierakstus…"
            : "Kad iepirkums tiek izsludināts, tas parādās atvērtajos konkursos."}
          {filtered && (
            <button
              type="button"
              onClick={() =>
                reset({ q: "", period: "upcoming", company: "", project: "" })
              }
            >
              Notīrīt atlasi
            </button>
          )}
        </p>
        <ScrollResults
          flow
          label="Plānoto iepirkumu rezultāti"
          initialLoading={!data}
          resetKey={selectionQuery}
          hasMore={hasMore}
          loading={busy}
          error={error}
          onLoadMore={loadMore}
        >
          <div
            style={{ visibility: stale || pending ? "hidden" : undefined }}
            aria-hidden={stale || pending || undefined}
            inert={stale || pending || undefined}
          >
            {data &&
              (data.items.length ? (
                groupByDay(data.items, (item) => item.planned_on).map(
                  (group, index) => (
                    <DayGroup
                      key={`${group.day}-${index}`}
                      heading={
                        group.day
                          ? dayHeading(group.day, today)
                          : "Bez plānotā datuma"
                      }
                      aside={group.day ? "plānots izsludināt" : null}
                    >
                      {group.items.map((item) => (
                        <PlanRow item={item} key={item.id} />
                      ))}
                    </DayGroup>
                  ),
                )
              ) : (
                <p className={s.empty}>
                  Šajā atlasē plāna ierakstu nav. Izmēģini citu tēmu vai
                  periodu.
                </p>
              ))}
            {capped && (
              <p className={s.empty}>
                Sašaurini meklējumu, lai apskatītu pārējos ierakstus.
              </p>
            )}
          </div>
        </ScrollResults>
        <PlanDataNote data={data} />
      </SectionLayout>
    </main>
  );
}

function PlanRail({
  q,
  selection,
  onSearch,
  onApply,
}: {
  /** The search text being typed. */
  q: string;
  selection: PlanFilters;
  onSearch: (text: string) => void;
  onApply: (changes: Partial<PlanFilters>) => void;
}) {
  return (
    <>
      <RailSearch
        label="Iepirkuma tēma, projekts vai saņēmējs"
        placeholder="Tēma, projekts, saņēmējs"
        value={q}
        onChange={onSearch}
      />
      {(selection.company || selection.project) && (
        <RailContext
          title={selection.company ? "Uzņēmuma projekti" : "Viens projekts"}
          clearLabel="Visi projekti"
          onClear={() => onApply({ company: "", project: "" })}
        >
          {selection.company ? (
            <>
              <Link href={`/company/${selection.company}`}>
                {selection.company}
              </Link>{" "}
              ir saņēmējs vai partneris. Tas nenozīmē atbilstību konkursam.
            </>
          ) : (
            <Link href={`/projects/${selection.project}`}>Atvērt projektu</Link>
          )}
        </RailContext>
      )}
      <Facet
        title="Plānotais izsludināšanas laiks"
        value={selection.period}
        onChange={(period) => onApply({ period })}
        options={periods}
      />
      <RailLinks>
        <Link href="/procurement/tenders">
          Atvērtie konkursi <ArrowRight size={13} aria-hidden="true" />
        </Link>
        <Link
          href={`/procurement${selection.company ? `?company=${selection.company}` : ""}`}
        >
          Līgumu dokumenti <ArrowRight size={13} aria-hidden="true" />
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

function PlanRow({ item }: { item: Plan }) {
  return (
    <li className={`${ledger.row} ${ledger.single}`}>
      <div className={ledger.what}>
        <span className={ledger.title}>{item.subject}</span>
        <div className={ledger.meta}>
          {item.project ? (
            <Link href={`/projects/${item.project.id}`}>
              {item.project.name || item.project_number}
            </Link>
          ) : (
            <span>{item.project_number}</span>
          )}
          {item.project?.recipient && (
            <Link
              href={`/company/${item.project.recipient.registration_number}`}
            >
              {item.project.recipient.name}
            </Link>
          )}
          {item.procedure && (
            <span className={ledger.quiet}>{item.procedure}</span>
          )}
          {item.date_state === "date_passed" && (
            <span className={ledger.soon}>Plānotais datums pagājis</span>
          )}
        </div>
        {item.match_reason && (
          <div className={ledger.reason}>{item.match_reason}</div>
        )}
        <details className={ledger.details}>
          <summary>
            Plāna detaļas <ChevronDown size={12} aria-hidden="true" />
          </summary>
          <dl>
            <div>
              <dt>Procedūra</dt>
              <dd>{item.procedure || "Nav norādīta"}</dd>
            </div>
            <div>
              <dt>Regulējums</dt>
              <dd>{item.legal_framework || "Nav norādīts"}</dd>
            </div>
            <div>
              <dt>Projekta numurs</dt>
              <dd>{item.project_number}</dd>
            </div>
            <div>
              <dt>Avota ieraksts</dt>
              <dd>{item.source_row}. datu ieraksts CSV failā</dd>
            </div>
          </dl>
          <div className={ledger.actions}>
            <a href={item.source_url} target="_blank" rel="noreferrer">
              CFLA avots <ArrowUpRight size={12} aria-hidden="true" />
            </a>
          </div>
        </details>
      </div>
    </li>
  );
}

function PlanDataNote({ data }: { data: PlanResults | null }) {
  return (
    <details className={s.sources}>
      <summary>Par plānu un avotiem</summary>
      <p>
        {data?.coverage_note ||
          "Šeit ir plānotie iepirkumi, nevis pārbaudīti atvērti konkursi. Plānā nav iepirkuma budžeta."}
      </p>
      {data && (
        <p>
          Vietējā kopija: {date(data.snapshot_at)} · CFLA 2021–2027 ·{" "}
          {data.license_id}.{" "}
          <a href={data.source_url} target="_blank" rel="noreferrer">
            Oficiālais plāns <ArrowUpRight size={13} aria-hidden="true" />
          </a>
        </p>
      )}
    </details>
  );
}
