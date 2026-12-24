"use client";

import { useCallback } from "react";
import { X } from "lucide-react";
import { dayHeading, groupByDay, onDay } from "@shared/lib/days";
import { date, number, plural } from "@shared/lib/format";
import type { TenderResults } from "@shared/lib/procurement";
import { eurShort } from "@shared/lib/procurement-extras";
import {
  dueWindows,
  noTenderFilters,
  parseTenderFilters,
  serializeTenderFilters,
  type TenderFilters,
} from "@shared/lib/tender-filters";
import { DayGroup } from "../ledger/ledger";
import TenderPreview from "../previews/tender-preview";
import ScrollResults from "../scroll-results";
import { usePagedResults } from "@shared/components/use-paged-results";
import { useUrlFilters } from "@shared/components/use-url-filters";
import { useMarkedRow } from "../workbench/marked-row";
import PaneHeader from "../workbench/pane-header";
import { PaneEmpty, PaneNote } from "../workbench/pane-parts";
import PaneSearch from "../workbench/pane-search";
import { RailActions } from "../workbench/rail";
import { ProcurementSections } from "../workbench/section-links";
import Workbench from "../workbench/workbench";
import DeadlineChart from "./deadline-chart";
import MatchedTenders from "./matched-tenders";
import TenderFilterRail from "./tender-filters";
import TenderRow from "./tender-row";

const maximumOffset = 10_000;

/** Currently open EIS and IUB procedures, grouped by deadline day. */
export default function OpenTenders() {
  const filters = useUrlFilters({
    path: "/procurement/tenders",
    parse: parseTenderFilters,
    serialize: serializeTenderFilters,
  });
  const { selection, q, pending, edit, apply, reset } = filters;
  const selectionQuery = serializeTenderFilters(selection);
  const paged = usePagedResults<TenderResults>({
    endpoint: "/api/v1/procurement/tenders",
    query: selectionQuery,
    maxOffset: maximumOffset,
    errorMessage: "Atvērtos konkursus neizdevās ielādēt.",
  });
  const { data, busy, error, stale, capped } = paged;
  const loadMore = useCallback(() => {
    if (!pending) paged.loadMore();
  }, [pending, paged.loadMore]);
  const today = data?.today || data?.as_of?.slice(0, 10) || "";
  const cpvOptions = cpvOptionsBySize(data, selection.cpv);
  const items = (data?.available && !stale && data.items) || [];
  const { marked, rowProps } = useMarkedRow(items.length, selectionQuery);
  const rail = (
    <>
      <ProcurementSections current="tenders" />
      <TenderFilterRail
        selection={selection}
        onApply={apply}
        onReset={reset}
        data={data}
        cpvOptions={cpvOptions}
      />
      <RailActions
        results="Rādīt konkursus"
        onClear={selectionQuery || q ? () => reset(noTenderFilters) : undefined}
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
              ? tenderSummary(data, selection)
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
      {data?.available && today && (data.days?.length ?? 0) > 0 && (
        <DeadlineChart
          days={data.days || []}
          today={today}
          selected={selection.day}
          range={selection.due ? dueWindows[selection.due] : null}
          onSelect={(day) => apply({ day, due: "" })}
        />
      )}
      <ScrollResults
        flow
        label="Atvērto konkursu rezultāti"
        initialLoading={!data || stale}
        resetKey={selectionQuery}
        hasMore={!pending && paged.hasMore}
        loading={busy}
        error={error}
        onLoadMore={loadMore}
      >
        {items.length > 0 && data && (
          <TendersByDay
            data={data}
            today={today}
            showBuyer={!selection.buyer}
            rowProps={rowProps}
          />
        )}
        {data?.available && !stale && !items.length && (
          <PaneEmpty title="Šajā atlasē atvērtu konkursu nav">
            Izmēģini citu jomu, termiņu vai meklējumu.
          </PaneEmpty>
        )}
        {capped && (
          <PaneNote>
            Sašaurini meklējumu, lai apskatītu pārējos konkursus.
          </PaneNote>
        )}
      </ScrollResults>
      <TenderSources data={data} />
    </Workbench>
  );
}

/** Largest areas first; the selected one stays listed even without tenders. */
function cpvOptionsBySize(data: TenderResults | null, selected: string) {
  const options = [...(data?.cpv_options || [])].sort(
    (a, b) => b.total - a.total,
  );
  if (selected && !options.some((option) => option.value === selected))
    options.unshift({ value: selected, label: null, total: 0 });
  return options;
}

/** "785 atvērti konkursi, 24 noslēdzas šodien vai rīt". */
function tenderSummary(data: TenderResults, selection: TenderFilters) {
  const dueByTomorrow = data.due_counts?.["1"] ?? 0;
  const total = `${number(data.total)} ${plural(data.total, "atvērts konkurss", "atvērti konkursi")}`;
  return !selection.day && !selection.due && dueByTomorrow > 0
    ? `${total}, ${number(dueByTomorrow)} noslēdzas šodien vai rīt`
    : total;
}

function TendersByDay({
  data,
  today,
  showBuyer,
  rowProps,
}: {
  data: TenderResults;
  today: string;
  showBuyer: boolean;
  rowProps: (index: number) => object;
}) {
  const dayTotals = new Map(data.days?.map((day) => [day.date, day.total]));
  return groupByDay(data.items, (item) => item.deadline_date).map((group) => {
    // The whole day's total; only its loaded tenders are listed.
    const total = group.day ? dayTotals.get(group.day) : null;
    return (
      <DayGroup
        key={group.day}
        heading={group.day ? dayHeading(group.day, today) : "Bez termiņa"}
        aside={
          total != null
            ? `${number(total)} ${plural(total, "konkurss", "konkursi")}`
            : null
        }
      >
        {group.items.map((item) => (
          <TenderRow
            key={item.id}
            item={item}
            showBuyer={showBuyer}
            rowProps={rowProps(data.items.indexOf(item))}
          />
        ))}
      </DayGroup>
    );
  });
}

function TenderSources({ data }: { data: TenderResults | null }) {
  return (
    <details className="data-note">
      <summary>Par datiem un avotiem</summary>
      <p>
        {data?.coverage_note ||
          "Atvērtie konkursi no EIS un IUB atvērtajiem datiem."}
      </p>
      {data?.available && !!data.priced && (
        <p>
          Paredzamā līgumcena publicēta {number(data.priced)} no{" "}
          {number(data.total)} konkursiem, kopā{" "}
          {eurShort(data.priced_amount ?? 0)}; diapazoni nav saskaitīti.
        </p>
      )}
      {data?.sources.length ? (
        <ul>
          {data.sources
            .filter((source) => source.key !== "eis_openings")
            .map((source) => (
              <li key={source.key}>
                <a href={source.dataset_url} target="_blank" rel="noreferrer">
                  {source.title}
                </a>{" "}
                · {source.publisher} · {source.licence} · kopija{" "}
                {date(source.acquired_at)}
              </li>
            ))}
        </ul>
      ) : null}
    </details>
  );
}
