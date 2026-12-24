"use client";

import { X } from "lucide-react";
import { onDay } from "@shared/lib/days";
import { number, plural } from "@shared/lib/format";
import type { TenderResults } from "@shared/lib/procurement";
import { eurShort } from "@shared/lib/procurement-extras";
import DeadlineChart from "@shared/components/procurement/deadline-chart";
import TenderSources from "@shared/components/procurement/tender-sources";
import { useOpenTenders } from "@shared/components/procurement/use-open-tenders";
import MatchedTenders from "./matched-tenders";
import OpenTendersRail from "./open-tenders-rail";
import ProcurementHeader from "./procurement-header";
import ScrollResults from "@shared/components/scroll-results";
import { DayGroup, SectionLayout, sectionStyles as s } from "./section-ui";
import TenderRow from "./tender-row";

/** Currently open EIS and IUB procedures, grouped by deadline day. */
export default function OpenTenders() {
  const tenders = useOpenTenders();
  const { selection, data, loading, error, stale, chart } = tenders;
  const outdated = stale || tenders.pending;

  return (
    <main id="main" className={`browse-page ${s.shell}`}>
      <ProcurementHeader view="tenders" />
      <SectionLayout rail={<OpenTendersRail tenders={tenders} />}>
        {selection.for ? (
          <MatchedTenders company={selection.for} />
        ) : (
          <>
            <p className={s.summary} aria-live="polite">
              {data?.available && !stale ? (
                <TenderSummary data={data} tenders={tenders} />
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
              {outdated && loading
                ? "Meklē…"
                : data?.available && data.priced
                  ? `Paredzamā līgumcena publicēta ${number(data.priced)} no tiem, kopā ${eurShort(data.priced_amount ?? 0)}; diapazoni nav saskaitīti.`
                  : ""}
              {tenders.filtered && (
                <button type="button" onClick={tenders.clear}>
                  Notīrīt atlasi
                </button>
              )}
            </p>
            {selection.day && (
              <div className={s.chips}>
                <button
                  type="button"
                  onClick={() => tenders.apply({ day: "" })}
                >
                  Termiņš {onDay(selection.day)}{" "}
                  <X size={12} aria-label="noņemt" />
                </button>
              </div>
            )}
            {chart && <DeadlineChart {...chart} />}
            <ScrollResults
              flow
              label="Atvērto konkursu rezultāti"
              initialLoading={!data}
              resetKey={tenders.query}
              hasMore={tenders.hasMore}
              loading={loading}
              error={error}
              onLoadMore={tenders.loadMore}
            >
              <div
                style={{ visibility: outdated ? "hidden" : undefined }}
                aria-hidden={outdated || undefined}
                inert={outdated || undefined}
              >
                {data?.available &&
                  data.items.length > 0 &&
                  tenders.days.map(({ day, heading, aside, items }) => (
                    <DayGroup key={day} heading={heading} aside={aside}>
                      {items.map((item) => (
                        <TenderRow
                          key={item.id}
                          item={item}
                          showBuyer={!selection.buyer}
                        />
                      ))}
                    </DayGroup>
                  ))}
                {data?.available && data.items.length === 0 && (
                  <p className={s.empty}>
                    Šajā atlasē atvērtu konkursu nav. Izmēģini citu jomu,
                    termiņu vai meklējumu.
                  </p>
                )}
                {tenders.capped && (
                  <p className={s.empty}>
                    Sašaurini meklējumu, lai apskatītu pārējos konkursus.
                  </p>
                )}
              </div>
            </ScrollResults>
            <details className={s.sources}>
              <summary>Par datiem un avotiem</summary>
              <p>{tenders.coverageNote}</p>
              <TenderSources data={data} />
            </details>
          </>
        )}
      </SectionLayout>
    </main>
  );
}

function TenderSummary({
  data,
  tenders: { selection, closingSoon },
}: {
  data: TenderResults;
  tenders: ReturnType<typeof useOpenTenders>;
}) {
  const area = data.cpv_options.find(
    (option) => option.value === selection.cpv,
  )?.label;
  return (
    <>
      {number(data.total)}{" "}
      {plural(data.total, "atvērts konkurss", "atvērti konkursi")}
      {area ? ` · ${area}` : ""}
      {selection.day ? ` ar termiņu ${onDay(selection.day)}` : ""}.{" "}
      {closingSoon > 0 && (
        <span>{number(closingSoon)} noslēdzas šodien vai rīt.</span>
      )}
    </>
  );
}
