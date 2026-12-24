"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { ArrowUpRight, ChevronDown } from "lucide-react";
import { date, number, plural } from "@shared/lib/format";
import {
  categoryLabels,
  eventFacts,
  eventRole,
  eventSubject,
  groupByYear,
  partyHref,
  bundleTitle,
  sharedDateLabel,
  shortDay,
  sourceLabels,
  timelineRows,
  unnamedParty,
  type ChronologyCategory,
  type ChronologyEvent,
  type ChronologyPage,
} from "@shared/lib/chronology";
import { usePagedResults } from "@shared/components/use-paged-results";
import { AboutData, More, Status, TabTitle, tab } from "@design/company-tab-ui";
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

function When({ day }: { day: string }) {
  return (
    <time className={styles.when} dateTime={day} title={date(day)}>
      {shortDay(day)}
      <span className="sr-only">{day.slice(0, 4)}</span>
    </time>
  );
}

function Event({ event }: { event: ChronologyEvent }) {
  const subject = eventSubject(event);
  const role = eventRole(event);
  const facts = eventFacts(event);
  const unnamed = event.party?.name === unnamedParty;
  return (
    <li className={styles.event} data-category={event.category}>
      <When day={event.date} />
      <i className={styles.dot} aria-hidden="true" />
      <div className={styles.what}>
        <p className={styles.headline}>
          <span className={styles.label}>{event.label}</span>
          {unnamed ? (
            <span className={styles.role}> (nosaukums nav publicēts)</span>
          ) : event.party ? (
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
      <span className={styles.kind}>{event.date_label}</span>
    </li>
  );
}

/** A run of same-day, same-type records, listed on request. */
function Bundle({ events }: { events: ChronologyEvent[] }) {
  return (
    <li className={styles.event} data-category={events[0].category}>
      <When day={events[0].date} />
      <i className={styles.dot} aria-hidden="true" />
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
      <span className={styles.kind}>{sharedDateLabel(events)}</span>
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
  const [only, setOnly] = useState<ChronologyCategory | null>(null);
  const items = data?.items;
  const categories = useMemo(
    () =>
      (Object.keys(categoryLabels) as ChronologyCategory[]).filter((key) =>
        items?.some((item) => item.category === key),
      ),
    [items],
  );
  const groups = useMemo(
    () =>
      groupByYear(
        (items || []).filter((item) => !only || item.category === only),
      ),
    [items, only],
  );
  const remaining = data ? data.total - data.items.length : 0;
  return (
    <section
      className={styles.chronology}
      aria-labelledby={showTitle ? `${subject}-chronology-title` : undefined}
      aria-label={showTitle ? undefined : "Hronoloģija"}
      aria-busy={busy}
    >
      {showTitle && (
        <TabTitle id={`${subject}-chronology-title`}>Hronoloģija</TabTitle>
      )}
      {busy && !data && <Status loading="Ielādējam hronoloģiju…" />}
      {error && !data && <Status error={error} onRetry={loadMore} />}
      {data && data.total === 0 && (
        <p className={tab.empty}>
          {subject === "person"
            ? "Nav lomu ar datumu."
            : "Nav notikumu ar datumu."}
        </p>
      )}
      {categories.length > 1 && (
        <div className={styles.legend} role="group" aria-label="Notikumu veidi">
          {categories.map((key) => (
            <button
              key={key}
              type="button"
              data-category={key}
              aria-pressed={only === key}
              onClick={() => setOnly(only === key ? null : key)}
            >
              {categoryLabels[key]}
            </button>
          ))}
        </div>
      )}
      {groups.length > 0 && (
        <ol className={styles.years}>
          {groups.map((group) => (
            <li key={group.year} className={styles.year}>
              <h3>{group.year}</h3>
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
      {only && groups.length === 0 && data && data.total > 0 && (
        <p className={tab.empty}>Ielādētajos notikumos šāda veida nav.</p>
      )}
      {data && (hasMore || (error && data)) && (
        <div className={styles.more}>
          {error && (
            <p role="alert" className={tab.empty}>
              {error}
            </p>
          )}
          <More
            left={remaining}
            onClick={loadMore}
            busy={busy}
            label={error ? "Mēģināt vēlreiz" : undefined}
          />
        </div>
      )}
      {data && (
        <AboutData>
          <p>{coverageNote}</p>
          <p>
            {number(data.total)} {plural(data.total, "notikums", "notikumi")} ·
            UR datu kopija {date(data.snapshot_at)}
          </p>
          {data.notes
            .filter((note) => note !== coverageNote)
            .map((note) => (
              <p key={note}>{note}</p>
            ))}
          {data.undated_count > 0 && (
            <p>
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
            </p>
          )}
          {paged.capped && (
            <p>
              Vecākie notikumi pārsniedz lappušu ierobežojumu; tie redzami avota
              datnēs.
            </p>
          )}
          {data.sources.length > 0 && (
            <ul>
              {data.sources.map((source) => (
                <li key={source.name}>
                  <a href={source.url} target="_blank" rel="noreferrer">
                    {sourceLabels[source.name] || source.name}
                  </a>{" "}
                  · {date(source.observed_at)}
                </li>
              ))}
            </ul>
          )}
        </AboutData>
      )}
    </section>
  );
}
