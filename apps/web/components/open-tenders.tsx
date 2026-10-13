"use client";

import Link from "next/link";
import { useCallback } from "react";
import { ArrowRight, X } from "lucide-react";
import { date, number, plural } from "@/lib/format";
import { dayHeading, groupByDay, onDay } from "@/lib/days";
import {
  matchReason,
  tenderDueLabels,
  type TenderDue,
  type TenderMatches,
  type TenderResults,
} from "@/lib/procurement";
import { eurShort } from "@/lib/procurement-extras";
import { useFetched } from "./company-tab-ui";
import DeadlineChart from "./deadline-chart";
import ProcurementHeader from "./procurement-header";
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
import TenderRow from "./tender-row";
import { usePagedResults } from "./use-paged-results";
import { useUrlFilters } from "./use-url-filters";

const maximumOffset = 10_000;
const dueWindows: Record<TenderDue, [number, number | null]> = {
  "1": [0, 1],
  "7": [2, 7],
  "14": [8, 14],
  later: [15, null],
};
const valueLabels = { published: "Publicēta", "1m": "Virs 1 milj. €" };

function parse(query: string) {
  const p = new URLSearchParams(query);
  const cpv = p.get("cpv") || "";
  const buyer = p.get("buyer") || "";
  const company = p.get("for") || "";
  const due = p.get("due") || "";
  const day = p.get("day") || "";
  const value = p.get("value") || "";
  return {
    q: (p.get("q") || "").slice(0, 200),
    cpv: /^[0-9]{2}$/.test(cpv) ? cpv : "",
    buyer: /^[0-9]{11}$/.test(buyer) ? buyer : "",
    for: /^[0-9]{11}$/.test(company) ? company : "",
    due: due in dueWindows ? (due as TenderDue) : ("" as const),
    day: /^20[0-9]{2}-[01][0-9]-[0-3][0-9]$/.test(day) ? day : "",
    value:
      value in valueLabels
        ? (value as keyof typeof valueLabels)
        : ("" as const),
  };
}
function serialize(values: ReturnType<typeof parse>) {
  const p = new URLSearchParams();
  if (values.q.trim()) p.set("q", values.q.trim());
  if (values.cpv) p.set("cpv", values.cpv);
  if (values.buyer) p.set("buyer", values.buyer);
  if (values.for) p.set("for", values.for);
  if (values.day) p.set("day", values.day);
  else if (values.due) p.set("due", values.due);
  if (values.value) p.set("value", values.value);
  return p.toString();
}
const cleared = {
  q: "",
  cpv: "",
  buyer: "",
  for: "",
  due: "",
  day: "",
  value: "",
} as const;

/** Open tenders whose CPV codes match a company's own contracts and bids, best match first. */
function MatchedTenders({ company }: { company: string }) {
  const { data, error, retry } = useFetched<TenderMatches>(
    `/api/v1/companies/${company}/tender-matches?limit=50`,
    "Atbilstošos konkursus neizdevās ielādēt.",
  );
  return (
    <>
      <p className={s.summary}>
        {!data && !error ? (
          "Meklē atbilstošos konkursus…"
        ) : data?.available ? (
          <>
            {number(data.total)}{" "}
            {plural(data.total, "atvērts konkurss", "atvērti konkursi")}{" "}
            <span>
              tajās CPV klasēs, kurās uzņēmums jau ir slēdzis līgumus vai
              iesniedzis piedāvājumus.
            </span>
          </>
        ) : (
          ""
        )}
      </p>
      <p className={s.status} role="status">
        {data && data.total > data.items.length
          ? `Parādīti ${number(data.items.length)} labāk atbilstošie.`
          : ""}
        {error && (
          <>
            {error}
            <button type="button" onClick={retry}>
              Mēģināt vēlreiz
            </button>
          </>
        )}
      </p>
      {data && !data.available && (
        <p className={s.empty}>Atvērto konkursu dati vēl nav importēti.</p>
      )}
      {data?.available &&
        (data.items.length ? (
          <ul className={s.ledger} style={{ marginTop: 12 }}>
            {data.items.map((item) => (
              <TenderRow
                key={item.id}
                item={item}
                showDate
                reason={matchReason(item.match)}
              />
            ))}
          </ul>
        ) : (
          <p className={s.empty}>
            {data.profile.length
              ? "Šobrīd nav atvērtu konkursu tajās CPV klasēs, kurās uzņēmums ir piedalījies."
              : "Uzņēmumam nav IUB līgumu vai EIS piedāvājumu ar CPV kodu, pēc kā meklēt."}
          </p>
        ))}
      {data?.note && (
        <details className={s.sources}>
          <summary>Kā atlasīts</summary>
          <p>{data.note}</p>
        </details>
      )}
    </>
  );
}

function Sources({ data }: { data: TenderResults | null }) {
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

/** Currently open EIS and IUB procedures, grouped by deadline day. */
export default function OpenTenders() {
  const { selection, q, pending, edit, apply, reset } = useUrlFilters({
    path: "/procurement/tenders",
    parse,
    serialize,
  });
  const selectionQuery = serialize(selection);
  const paged = usePagedResults<TenderResults>({
    endpoint: "/api/v1/procurement/tenders",
    query: selectionQuery,
    maxOffset: maximumOffset,
    errorMessage: "Atvērtos konkursus neizdevās ielādēt.",
  });
  const { data, busy, error, stale, capped } = paged;
  const hasMore = !pending && paged.hasMore;
  const loadMore = useCallback(() => {
    if (!pending) paged.loadMore();
  }, [pending, paged.loadMore]);
  const today = data?.today || data?.as_of?.slice(0, 10) || "";
  const dayTotals = new Map((data?.days || []).map((d) => [d.date, d.total]));
  const cpvOptions = [...(data?.cpv_options || [])].sort(
    (a, b) => b.total - a.total,
  );
  if (selection.cpv && !cpvOptions.some((o) => o.value === selection.cpv))
    cpvOptions.unshift({ value: selection.cpv, label: null, total: 0 });
  const buyerName =
    data?.buyer?.name ||
    data?.items.find(
      (item) => item.buyer.registration_number === selection.buyer,
    )?.buyer.name;
  const area = cpvOptions.find((o) => o.value === selection.cpv);
  const filtered =
    !!q ||
    !!selection.cpv ||
    !!selection.buyer ||
    !!selection.due ||
    !!selection.day ||
    !!selection.value;
  const soon = data?.due_counts?.["1"] ?? 0;

  const rail = selection.for ? (
    <RailContext
      title="Atbilst uzņēmuma pieredzei"
      clearLabel="Visi atvērtie konkursi"
      onClear={() => reset(cleared)}
    >
      <Link href={`/company/${selection.for}?section=contracts#details`}>
        Uzņēmuma iepirkumi
      </Link>
    </RailContext>
  ) : (
    <>
      <RailSearch
        label="Meklēt atvērtos konkursus"
        placeholder="Iepirkums, pasūtītājs, numurs"
        value={q}
        onChange={edit}
      />
      {selection.buyer && (
        <RailContext
          title="Pasūtītājs"
          clearLabel="Visi pasūtītāji"
          onClear={() => apply({ buyer: "" })}
        >
          <Link href={`/company/${selection.buyer}`}>
            {buyerName || selection.buyer}
          </Link>
        </RailContext>
      )}
      <Facet
        title="Iesniegšanas termiņš"
        value={selection.day ? "day" : selection.due}
        onChange={(due) =>
          due !== "day" && apply({ due: due as TenderDue | "", day: "" })
        }
        options={[
          {
            value: "",
            label: "Visi",
            count: data?.due_counts
              ? Object.values(data.due_counts).reduce((a, b) => a + b, 0)
              : null,
          },
          ...(Object.keys(dueWindows) as TenderDue[]).map((key) => ({
            value: key,
            label: tenderDueLabels[key],
            count: data?.due_counts?.[key] ?? null,
          })),
          ...(selection.day
            ? [
                {
                  value: "day",
                  label: onDay(selection.day),
                  count: dayTotals.get(selection.day) ?? null,
                },
              ]
            : []),
        ]}
      />
      <Facet
        title="CPV joma"
        value={selection.cpv}
        onChange={(cpv) => apply({ cpv })}
        limit={8}
        moreLabel={`Visas jomas (${cpvOptions.length})`}
        options={[
          {
            value: "",
            label: "Visas jomas",
            count: null,
          },
          ...cpvOptions.map((option) => ({
            value: option.value,
            label: option.label || `CPV ${option.value}`,
            title: `CPV ${option.value}${option.label ? ` · ${option.label}` : ""}`,
            count: option.total,
          })),
        ]}
      />
      <Facet
        title="Paredzamā līgumcena"
        value={selection.value}
        onChange={(value) =>
          apply({ value: value as keyof typeof valueLabels | "" })
        }
        options={[
          { value: "", label: "Visas", count: null },
          ...(Object.keys(valueLabels) as (keyof typeof valueLabels)[]).map(
            (key) => ({
              value: key,
              label: valueLabels[key],
              count: data?.value_counts?.[key] ?? null,
            }),
          ),
        ]}
      />
      <RailLinks>
        <Link href="/procurement/market">
          Tirgus pa CPV jomām <ArrowRight size={13} aria-hidden="true" />
        </Link>
        <Link href="/projects/opportunities">
          Plānotie iepirkumi (CFLA) <ArrowRight size={13} aria-hidden="true" />
        </Link>
      </RailLinks>
    </>
  );

  return (
    <main id="main" className={`browse-page ${s.shell}`}>
      <ProcurementHeader view="tenders" />
      <SectionLayout rail={rail}>
        {selection.for ? (
          <MatchedTenders company={selection.for} />
        ) : (
          <>
            <p className={s.summary} aria-live="polite">
              {data?.available && !stale ? (
                <>
                  {number(data.total)}{" "}
                  {plural(data.total, "atvērts konkurss", "atvērti konkursi")}
                  {area?.label ? ` · ${area.label}` : ""}
                  {selection.day
                    ? ` ar termiņu ${onDay(selection.day)}`
                    : ""}.{" "}
                  {!selection.day && !selection.due && soon > 0 && (
                    <span>{number(soon)} noslēdzas šodien vai rīt.</span>
                  )}
                </>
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
              {(stale || pending) && busy
                ? "Meklē…"
                : data?.available && data.priced
                  ? `Paredzamā līgumcena publicēta ${number(data.priced)} no tiem, kopā ${eurShort(data.priced_amount ?? 0)}; diapazoni nav saskaitīti.`
                  : ""}
              {filtered && (
                <button type="button" onClick={() => reset(cleared)}>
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
                {data?.available &&
                  (data.items.length ? (
                    groupByDay(data.items, (item) => item.deadline_date).map(
                      (group) => {
                        const total = group.day
                          ? dayTotals.get(group.day)
                          : null;
                        return (
                          <DayGroup
                            key={group.day}
                            heading={
                              group.day
                                ? dayHeading(group.day, today)
                                : "Bez termiņa"
                            }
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
                                showBuyer={!selection.buyer}
                              />
                            ))}
                          </DayGroup>
                        );
                      },
                    )
                  ) : (
                    <p className={s.empty}>
                      Šajā atlasē atvērtu konkursu nav. Izmēģini citu jomu,
                      termiņu vai meklējumu.
                    </p>
                  ))}
                {capped && (
                  <p className={s.empty}>
                    Sašaurini meklējumu, lai apskatītu pārējos konkursus.
                  </p>
                )}
              </div>
            </ScrollResults>
            <Sources data={data} />
          </>
        )}
      </SectionLayout>
    </main>
  );
}
