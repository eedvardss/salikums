"use client";

import Link from "next/link";
import { ArrowRight, ArrowUpRight, ChevronDown } from "lucide-react";
import { date, number, plural } from "@shared/lib/format";
import { fundingCallsUrl } from "@shared/lib/funding";
import {
  type Plan,
  type PlanResults,
  planFacts,
  planPeriods,
} from "@shared/lib/plans";
import ledger from "./ledger.module.css";
import ProjectsHeader from "./projects-header";
import ScrollResults from "@shared/components/scroll-results";
import {
  DayGroup,
  Facet,
  RailContext,
  RailLinks,
  RailSearch,
  SectionLayout,
  sectionStyles as s,
} from "./section-ui";
import { usePlannedProcurements } from "@shared/components/projects/use-planned-procurements";

/** /projects/opportunities: procurements that EU-funded projects plan to announce. */
export default function OpportunitiesSearch() {
  const plans = usePlannedProcurements();
  const { data, loading, error, stale } = plans;
  const outdated = stale || plans.pending;
  return (
    <main id="main" className={`browse-page ${s.shell}`}>
      <ProjectsHeader view="business" />
      <SectionLayout rail={<PlanRail plans={plans} />}>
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
          {outdated && loading
            ? "Meklē plāna ierakstus…"
            : "Kad iepirkums tiek izsludināts, tas parādās atvērtajos konkursos."}
          {plans.clear && (
            <button type="button" onClick={plans.clear}>
              Notīrīt atlasi
            </button>
          )}
        </p>
        <ScrollResults
          flow
          label="Plānoto iepirkumu rezultāti"
          initialLoading={!data}
          resetKey={plans.query}
          hasMore={plans.hasMore}
          loading={loading}
          error={error}
          onLoadMore={plans.loadMore}
        >
          <div
            style={{ visibility: outdated ? "hidden" : undefined }}
            aria-hidden={outdated || undefined}
            inert={outdated || undefined}
          >
            {data &&
              (data.items.length ? (
                plans.days.map(({ key, heading, aside, items }) => (
                  <DayGroup key={key} heading={heading} aside={aside}>
                    {items.map((item) => (
                      <PlanRow item={item} key={item.id} />
                    ))}
                  </DayGroup>
                ))
              ) : (
                <p className={s.empty}>
                  Šajā atlasē plāna ierakstu nav. Izmēģini citu tēmu vai
                  periodu.
                </p>
              ))}
            {plans.capped && (
              <p className={s.empty}>
                Sašaurini meklējumu, lai apskatītu pārējos ierakstus.
              </p>
            )}
          </div>
        </ScrollResults>
        <PlanDataNote data={data} coverageNote={plans.coverageNote} />
      </SectionLayout>
    </main>
  );
}

function PlanRail({
  plans: { q, selection, edit, apply },
}: {
  plans: ReturnType<typeof usePlannedProcurements>;
}) {
  return (
    <>
      <RailSearch
        label="Iepirkuma tēma, projekts vai saņēmējs"
        placeholder="Tēma, projekts, saņēmējs"
        value={q}
        onChange={edit}
      />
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
            <Link href={`/projects/${selection.project}`}>Atvērt projektu</Link>
          )}
        </RailContext>
      )}
      <Facet
        title="Plānotais izsludināšanas laiks"
        value={selection.period}
        onChange={(period) => apply({ period })}
        options={planPeriods}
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
        <a href={fundingCallsUrl} target="_blank" rel="noreferrer">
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
            {planFacts(item).map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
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

function PlanDataNote({
  data,
  coverageNote,
}: {
  data: PlanResults | null;
  coverageNote: string;
}) {
  return (
    <details className={s.sources}>
      <summary>Par plānu un avotiem</summary>
      <p>{coverageNote}</p>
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
