"use client";

import Link from "next/link";
import { date, number, plural } from "@shared/lib/format";
import { type PlanResults, planPeriods } from "@shared/lib/plans";
import { DayGroup } from "../ledger/ledger";
import PlanPreview from "../previews/plan-preview";
import ScrollResults from "@shared/components/scroll-results";
import { usePlannedProcurements } from "@shared/components/projects/use-planned-procurements";
import { useMarkedRow } from "../workbench/marked-row";
import PaneHeader from "../workbench/pane-header";
import { PaneEmpty, PaneNote } from "../workbench/pane-parts";
import PaneSearch from "../workbench/pane-search";
import { RailActions, RailChoice, RailContext } from "../workbench/rail";
import { ProjectSections } from "../workbench/section-links";
import Workbench from "../workbench/workbench";
import { CflaCalls } from "./project-search";
import PlanRow from "./plan-row";

/** /projects/opportunities: procurements that EU-funded projects plan to announce. */
export default function PlannedProcurements() {
  const plans = usePlannedProcurements();
  const { selection, q, query, edit, apply, data, error, stale } = plans;
  const items = (!stale && data?.items) || [];
  const { marked, rowProps } = useMarkedRow(items.length, query);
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
            options={planPeriods}
          />
          <CflaCalls />
          <RailActions results="Rādīt plānus" onClear={plans.clear} />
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
        resetKey={query}
        hasMore={plans.hasMore}
        loading={plans.loading}
        error={error}
        onLoadMore={plans.loadMore}
      >
        {data && !stale && !items.length && (
          <PaneEmpty title="Šajā atlasē plāna ierakstu nav">
            Izmēģini citu tēmu vai periodu.
          </PaneEmpty>
        )}
        {!stale &&
          plans.days.map(({ key, heading, aside, items: dayItems }) => (
            <DayGroup key={key} heading={heading} aside={aside}>
              {dayItems.map((item) => (
                <PlanRow
                  item={item}
                  key={item.id}
                  rowProps={rowProps(items.indexOf(item))}
                />
              ))}
            </DayGroup>
          ))}
        {plans.capped && (
          <PaneNote>
            Sašaurini meklējumu, lai apskatītu pārējos ierakstus.
          </PaneNote>
        )}
      </ScrollResults>
      <PlanDataNote data={data} coverageNote={plans.coverageNote} />
    </Workbench>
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
    <details className="data-note">
      <summary>Par plānu un avotiem</summary>
      <p>
        Plānotais datums nav piedāvājumu termiņš. Kad iepirkums tiek
        izsludināts, tas parādās{" "}
        <Link href="/procurement/tenders">atvērtajos konkursos</Link>.
      </p>
      <p>{coverageNote}</p>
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
