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
import DeadlineChart from "./deadline-chart";
import MatchedTenders from "./matched-tenders";
import OpenTendersRail from "./open-tenders-rail";
import ProcurementHeader from "./procurement-header";
import ScrollResults from "./scroll-results";
import { DayGroup, SectionLayout, sectionStyles as s } from "./section-ui";
import TenderRow from "./tender-row";
import { usePagedResults } from "@shared/components/use-paged-results";
import { useUrlFilters } from "@shared/components/use-url-filters";

const maximumOffset = 10_000;

/** Currently open EIS and IUB procedures, grouped by deadline day. */
export default function OpenTenders() {
  const { selection, q, pending, edit, apply, reset } = useUrlFilters({
    path: "/procurement/tenders",
    parse: parseTenderFilters,
    serialize: serializeTenderFilters,
  });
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
  const outdated = stale || pending;
  const today = data?.today || data?.as_of?.slice(0, 10) || "";
  const cpvOptions = cpvOptionsBySize(data, selection.cpv);
  const filtered =
    !!q ||
    !!selection.cpv ||
    !!selection.buyer ||
    !!selection.due ||
    !!selection.day ||
    !!selection.value;

  return (
    <main id="main" className={`browse-page ${s.shell}`}>
      <ProcurementHeader view="tenders" />
      <SectionLayout
        rail={
          <OpenTendersRail
            selection={selection}
            q={q}
            onSearch={edit}
            onApply={apply}
            onReset={reset}
            data={data}
            cpvOptions={cpvOptions}
          />
        }
      >
        {selection.for ? (
          <MatchedTenders company={selection.for} />
        ) : (
          <>
            <p className={s.summary} aria-live="polite">
              {data?.available && !stale ? (
                <TenderSummary
                  data={data}
                  selection={selection}
                  area={
                    cpvOptions.find((option) => option.value === selection.cpv)
                      ?.label
                  }
                />
              ) : data && !data.available ? (
                "Atvērto konkursu dati vēl nav importēti."
              ) : (
                <span>
                  {error
                    ? "Dati šobrīd nav pieejami."
                    : "Ielādē atvērtos konkursus…"}
                </span>
              )}
            </p>
            <p className={s.status} role="status">
              {outdated && busy
                ? "Meklē…"
                : data?.available && data.priced
                  ? `Paredzamā līgumcena publicēta ${number(data.priced)} no tiem, kopā ${eurShort(data.priced_amount ?? 0)}; diapazoni nav saskaitīti.`
                  : ""}
              {filtered && (
                <button type="button" onClick={() => reset(noTenderFilters)}>
                  Notīrīt atlasi
                </button>
              )}
            </p>
            {selection.day && (
              <div className={s.chips}>
                <button type="button" onClick={() => apply({ day: "" })}>
                  Termiņš {onDay(selection.day)}{" "}
                  <X size={12} aria-label="noņemt" />
                </button>
              </div>
            )}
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
              initialLoading={!data}
              resetKey={selectionQuery}
              hasMore={!pending && paged.hasMore}
              loading={busy}
              error={error}
              onLoadMore={loadMore}
            >
              <div
                style={{ visibility: outdated ? "hidden" : undefined }}
                aria-hidden={outdated || undefined}
                inert={outdated || undefined}
              >
                {data?.available && data.items.length > 0 && (
                  <TendersByDay
                    data={data}
                    today={today}
                    showBuyer={!selection.buyer}
                  />
                )}
                {data?.available && data.items.length === 0 && (
                  <p className={s.empty}>
                    Šajā atlasē atvērtu konkursu nav. Izmēģini citu jomu,
                    termiņu vai meklējumu.
                  </p>
                )}
                {capped && (
                  <p className={s.empty}>
                    Sašaurini meklējumu, lai apskatītu pārējos konkursus.
                  </p>
                )}
              </div>
            </ScrollResults>
            <TenderSources data={data} />
          </>
        )}
      </SectionLayout>
    </main>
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

function TenderSummary({
  data,
  selection,
  area,
}: {
  data: TenderResults;
  selection: TenderFilters;
  /** Name of the selected CPV area. */
  area?: string | null;
}) {
  const dueByTomorrow = data.due_counts?.["1"] ?? 0;
  return (
    <>
      {number(data.total)}{" "}
      {plural(data.total, "atvērts konkurss", "atvērti konkursi")}
      {area ? ` · ${area}` : ""}
      {selection.day ? ` ar termiņu ${onDay(selection.day)}` : ""}.{" "}
      {!selection.day && !selection.due && dueByTomorrow > 0 && (
        <span>{number(dueByTomorrow)} noslēdzas šodien vai rīt.</span>
      )}
    </>
  );
}

function TendersByDay({
  data,
  today,
  showBuyer,
}: {
  data: TenderResults;
  today: string;
  showBuyer: boolean;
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
          <TenderRow key={item.id} item={item} showBuyer={showBuyer} />
        ))}
      </DayGroup>
    );
  });
}

function TenderSources({ data }: { data: TenderResults | null }) {
  return (
    <details className={s.sources}>
      <summary>Par datiem un avotiem</summary>
      <p>
        {data?.coverage_note ||
          "Atvērtie konkursi no EIS un IUB atvērtajiem datiem."}
      </p>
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
