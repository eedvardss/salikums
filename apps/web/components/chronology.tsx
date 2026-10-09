"use client";

import { useMemo } from "react";
import Link from "next/link";
import { ArrowUpRight, ChevronDown, Info } from "lucide-react";
import { date, number, plural } from "@/lib/format";
import {
  categoryLabels,
  eventFacts,
  eventRole,
  eventSubject,
  groupByYear,
  partyHref,
  bundleTitle,
  sharedDateLabel,
  sourceLabels,
  timelineRows,
  yearCaption,
  type ChronologyCategory,
  type ChronologyEvent,
  type ChronologyPage,
} from "@/lib/chronology";
import { usePagedResults } from "./use-paged-results";
import styles from "./chronology.module.css";

const coverageNote =
  "Hronoloģijā redzami tikai notikumi ar datumu UR datu kopijā; vēsturiskie ieraksti var būt nepilnīgi.";

function FlowEnd({
  end,
}: {
  end: NonNullable<ChronologyEvent["flow"]>["from"];
}) {
  if (!end) return <>—</>;
  const label = end.name || end.code;
  return end.registration_number ? (
    <Link href={`/company/${end.registration_number}`}>{label}</Link>
  ) : (
    <>{label}</>
  );
}

/** The role holder (or, on a person page, the company) with its link. */
function Party({ event }: { event: ChronologyEvent }) {
  if (!event.party) return null;
  const href = partyHref(event.party);
  // A very long last word may still wrap, so it is not glued to the arrow.
  const last = event.party.name.lastIndexOf(" ") + 1;
  const cut =
    event.party.name.length - last > 24 ? event.party.name.length : last;
  const head = event.party.name.slice(0, cut),
    tail = event.party.name.slice(cut);
  return (
    <>
      {href ? (
        <Link href={href} className={styles.party}>
          {head}
          {/* The arrow stays with the last word instead of wrapping alone. */}
          <span className={styles.nowrap}>
            {tail}
            <ArrowUpRight size={12} aria-hidden="true" />
          </span>
        </Link>
      ) : (
        <span>{event.party.name}</span>
      )}
      {event.party.status && event.party.status !== "active" && (
        <span className={styles.inactive}> · neaktīvs uzņēmums</span>
      )}
    </>
  );
}

function When({ day, label }: { day: string; label: string | null }) {
  return (
    <span className={styles.when}>
      <time dateTime={day}>{date(day)}</time>
      {label && <small>{label}</small>}
    </span>
  );
}

function Event({ event }: { event: ChronologyEvent }) {
  const subject = eventSubject(event);
  const role = eventRole(event);
  const facts = eventFacts(event);
  return (
    <li className={styles.event} data-category={event.category}>
      <When day={event.date} label={event.date_label} />
      <div className={styles.what}>
        <p className={styles.headline}>
          <span className={styles.label}>{event.label}</span>
          {event.party ? (
            <>
              {": "}
              <Party event={event} />
            </>
          ) : subject ? (
            <>
              {": "}
              <span>{subject}</span>
            </>
          ) : null}
          {role && <span className={styles.role}> — {role}</span>}
        </p>
        {event.flow && (
          <p className={styles.flow}>
            <FlowEnd end={event.flow.from} /> → <FlowEnd end={event.flow.to} />
          </p>
        )}
        {facts.length > 0 && (
          <p className={styles.facts}>{facts.join(" · ")}</p>
        )}
      </div>
    </li>
  );
}

/** A run of same-day, same-type records, listed on request. */
function Bundle({ events }: { events: ChronologyEvent[] }) {
  return (
    <li className={styles.event} data-category={events[0].category}>
      <When day={events[0].date} label={sharedDateLabel(events)} />
      <div className={styles.what}>
        <p className={styles.headline}>
          <span className={styles.label}>{bundleTitle(events)}</span>
        </p>
        <details className={styles.bundle}>
          <summary>
            Rādīt sarakstu <ChevronDown size={12} aria-hidden="true" />
          </summary>
          <ul>
            {events.map((event) => {
              const role = eventRole(event);
              const facts = eventFacts(event);
              return (
                <li key={event.id}>
                  {event.party ? (
                    <Party event={event} />
                  ) : (
                    <span>{eventSubject(event) || event.label}</span>
                  )}
                  {role && <span className={styles.role}> — {role}</span>}
                  {facts.length > 0 && (
                    <span className={styles.facts}> · {facts.join(" · ")}</span>
                  )}
                </li>
              );
            })}
          </ul>
        </details>
      </div>
    </li>
  );
}

/**
 * Dated register events, newest first, grouped by year and paged on request.
 * `endpoint` is the API path without a query, e.g. `/api/v1/companies/…/chronology`.
 */
export default function Chronology({
  endpoint,
  subject,
  showTitle = true,
}: {
  endpoint: string;
  /** "company": role holders are linked; "person": companies are linked. */
  subject: "company" | "person";
  /** Off where a surrounding disclosure already names the section. */
  showTitle?: boolean;
}) {
  const paged = usePagedResults<ChronologyPage>({
    endpoint,
    query: "",
    limit: 100,
    maxOffset: 10000,
    errorMessage: "Hronoloģiju neizdevās ielādēt.",
    nextPageErrorMessage: "Neizdevās ielādēt vecākus notikumus.",
  });
  const { data, busy, error, hasMore, loadMore } = paged;
  const groups = useMemo(() => groupByYear(data?.items || []), [data]);
  const yearTotals = useMemo(
    () => new Map((data?.years || []).map((y) => [y.year, y.count])),
    [data],
  );
  const categories = useMemo(
    () =>
      (Object.keys(categoryLabels) as ChronologyCategory[]).filter((key) =>
        data?.items.some((item) => item.category === key),
      ),
    [data],
  );
  const remaining = data ? data.total - data.items.length : 0;
  return (
    <section
      className={styles.chronology}
      aria-labelledby={showTitle ? `${subject}-chronology-title` : undefined}
      aria-label={showTitle ? undefined : "Hronoloģija"}
      aria-busy={busy}
    >
      <div className={styles.heading}>
        {showTitle && <h2 id={`${subject}-chronology-title`}>Hronoloģija</h2>}
        {data && (
          <span>
            {number(data.total)} {plural(data.total, "notikums", "notikumi")}
            {" · "}UR datu kopija {date(data.snapshot_at)}
          </span>
        )}
      </div>
      <p className={styles.note}>
        <Info size={13} aria-hidden="true" />
        {coverageNote}
      </p>
      {busy && !data && (
        <p role="status" className="empty-inline">
          Ielādējam hronoloģiju…
        </p>
      )}
      {error && !data && (
        <p role="alert" className="empty-inline">
          {error}{" "}
          <button type="button" className="text-button" onClick={loadMore}>
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      {data && data.total === 0 && (
        <p className="empty-inline">
          {subject === "person"
            ? "Šīs personas lomām UR datu kopijā nav publicētu datumu."
            : "Šim uzņēmumam UR datu kopijā nav notikumu ar datumu."}
        </p>
      )}
      {categories.length > 1 && (
        <ul className={styles.legend} aria-label="Notikumu veidi">
          {categories.map((key) => (
            <li key={key} data-category={key}>
              {categoryLabels[key]}
            </li>
          ))}
        </ul>
      )}
      {groups.length > 0 && (
        <ol className={styles.years}>
          {groups.map((group) => (
            <li key={group.year} className={styles.year}>
              <h3>
                {group.year}
                <small>
                  {yearCaption(group.items.length, yearTotals.get(group.year))}
                </small>
              </h3>
              <ol className={styles.events}>
                {timelineRows(group.items).map((row) =>
                  row.kind === "bundle" ? (
                    <Bundle key={row.key} events={row.events} />
                  ) : (
                    <Event key={row.event.id} event={row.event} />
                  ),
                )}
              </ol>
            </li>
          ))}
        </ol>
      )}
      {data && (hasMore || (error && data)) && (
        <div className={styles.more}>
          {error && (
            <p role="alert" className="empty-inline">
              {error}
            </p>
          )}
          <button
            type="button"
            className="button small"
            onClick={loadMore}
            aria-busy={busy}
          >
            {busy ? (
              "Ielādē…"
            ) : (
              <>
                {error ? "Mēģināt vēlreiz" : "Rādīt vairāk"}
                {!error && remaining > 0 && (
                  <small>
                    {" "}
                    · vēl {number(remaining)}{" "}
                    {plural(remaining, "notikums", "notikumi")}
                  </small>
                )}
                <ChevronDown size={13} aria-hidden="true" />
              </>
            )}
          </button>
        </div>
      )}
      {paged.capped && (
        <p className="source-note">
          Vecākie notikumi pārsniedz lappušu ierobežojumu; tie redzami avota
          datnēs.
        </p>
      )}
      {data && (
        <details className={styles.about}>
          <summary>
            <Info size={13} aria-hidden="true" />
            Par hronoloģijas datiem
          </summary>
          <ul>
            {data.notes
              .filter((note) => note !== coverageNote)
              .map((note) => (
                <li key={note}>{note}</li>
              ))}
            {data.undated_count > 0 && (
              <li>
                {number(data.undated_count)}{" "}
                {plural(
                  data.undated_count,
                  "avota ierakstam",
                  "avota ierakstiem",
                )}{" "}
                nav izmantojama datuma, tāpēc{" "}
                {data.undated_count === 1
                  ? "tas nav parādīts"
                  : "tie nav parādīti"}
                .
              </li>
            )}
          </ul>
          {data.sources.length > 0 && (
            <ul className={styles.sources}>
              {data.sources.map((source) => (
                <li key={source.name}>
                  <a href={source.url} target="_blank" rel="noreferrer">
                    {sourceLabels[source.name] || source.name}
                    <ArrowUpRight size={11} aria-hidden="true" />
                  </a>
                  <span>{date(source.observed_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </details>
      )}
    </section>
  );
}
