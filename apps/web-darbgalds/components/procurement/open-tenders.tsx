"use client";

import { X } from "lucide-react";
import { onDay } from "@shared/lib/days";
import { number, plural } from "@shared/lib/format";
import type { TenderResults } from "@shared/lib/procurement";
import { eurShort } from "@shared/lib/procurement-extras";
import { DayGroup } from "../ledger/ledger";
import TenderPreview from "../previews/tender-preview";
import ScrollResults from "@shared/components/scroll-results";
import DeadlineChart from "@shared/components/procurement/deadline-chart";
import TenderSources from "@shared/components/procurement/tender-sources";
import { useOpenTenders } from "@shared/components/procurement/use-open-tenders";
import { useMarkedRow } from "../workbench/marked-row";
import PaneHeader from "../workbench/pane-header";
import { PaneEmpty, PaneNote } from "../workbench/pane-parts";
import PaneSearch from "../workbench/pane-search";
import { RailActions } from "../workbench/rail";
import { ProcurementSections } from "../workbench/section-links";
import Workbench from "../workbench/workbench";
import MatchedTenders from "./matched-tenders";
import TenderFilterRail from "./tender-filters";
import TenderRow from "./tender-row";

/** Currently open EIS and IUB procedures, grouped by deadline day. */
export default function OpenTenders() {
  const tenders = useOpenTenders();
  const { selection, q, query, edit, apply, data, error, stale, chart } =
    tenders;
  const items = (data?.available && !stale && data.items) || [];
  const { marked, rowProps } = useMarkedRow(items.length, query);
  const rail = (
    <>
      <ProcurementSections current="tenders" />
      <TenderFilterRail tenders={tenders} />
      <RailActions
        results="Rādīt konkursus"
        onClear={tenders.filtered ? tenders.clear : undefined}
      />
    </>
  );
  if (selection.for)
    return <MatchedTenders company={selection.for} rail={rail} />;
  return (
    <Workbench
      railLabel="Filtri"
      workLabel="Konkursi"
      rail={rail}
      preview
      side={items[marked] && <TenderPreview item={items[marked]} />}
    >
      <PaneSearch
        label="Meklēt atvērtos konkursus"
        placeholder="Iepirkums, pasūtītājs, numurs"
        value={q}
        onChange={edit}
        onSubmit={() => apply()}
      />
      <PaneHeader
        title="Atvērtie konkursi"
        meta={
          data && !data.available
            ? "Atvērto konkursu dati vēl nav importēti."
            : data && !stale
              ? tenderSummary(data, tenders.closingSoon)
              : error
                ? ""
                : "Ielādē atvērtos konkursus…"
        }
      >
        {selection.day && (
          <button
            type="button"
            className="button"
            onClick={() => apply({ day: "" })}
          >
            Termiņš {onDay(selection.day)}
            <X size={14} aria-label="noņemt" />
          </button>
        )}
      </PaneHeader>
      {chart && <DeadlineChart {...chart} />}
      <ScrollResults
        flow
        label="Atvērto konkursu rezultāti"
        initialLoading={!data || stale}
        resetKey={query}
        hasMore={tenders.hasMore}
        loading={tenders.loading}
        error={error}
        onLoadMore={tenders.loadMore}
      >
        {items.length > 0 &&
          tenders.days.map(({ day, heading, aside, items: dayItems }) => (
            <DayGroup key={day} heading={heading} aside={aside}>
              {dayItems.map((item) => (
                <TenderRow
                  key={item.id}
                  item={item}
                  showBuyer={!selection.buyer}
                  rowProps={rowProps(items.indexOf(item))}
                />
              ))}
            </DayGroup>
          ))}
        {data?.available && !stale && !items.length && (
          <PaneEmpty title="Šajā atlasē atvērtu konkursu nav">
            Izmēģini citu jomu, termiņu vai meklējumu.
          </PaneEmpty>
        )}
        {tenders.capped && (
          <PaneNote>
            Sašaurini meklējumu, lai apskatītu pārējos konkursus.
          </PaneNote>
        )}
      </ScrollResults>
      <TendersDataNote data={data} coverageNote={tenders.coverageNote} />
    </Workbench>
  );
}

/** "785 atvērti konkursi, 24 noslēdzas šodien vai rīt". */
function tenderSummary(data: TenderResults, closingSoon: number) {
  const total = `${number(data.total)} ${plural(data.total, "atvērts konkurss", "atvērti konkursi")}`;
  return closingSoon > 0
    ? `${total}, ${number(closingSoon)} noslēdzas šodien vai rīt`
    : total;
}

function TendersDataNote({
  data,
  coverageNote,
}: {
  data: TenderResults | null;
  coverageNote: string;
}) {
  return (
    <details className="data-note">
      <summary>Par datiem un avotiem</summary>
      <p>{coverageNote}</p>
      {data?.available && !!data.priced && (
        <p>
          Paredzamā līgumcena publicēta {number(data.priced)} no{" "}
          {number(data.total)} konkursiem, kopā{" "}
          {eurShort(data.priced_amount ?? 0)}; diapazoni nav saskaitīti.
        </p>
      )}
      <TenderSources data={data} />
    </details>
  );
}
