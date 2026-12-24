"use client";

import { ArrowUpRight } from "lucide-react";
import { number, plural } from "../lib/format";
import {
  checkedLists,
  confirmed,
  entryFacts,
  hiddenNote,
  listDate,
  matchLabel,
  strengthText,
  type CompanySanctions as Result,
  type SanctionsMatch,
  type SanctionsSource,
} from "../lib/sanctions";
import {
  AboutData,
  Block,
  Chip,
  Empty,
  Stats,
  Status,
  TabTitle,
  tab,
} from "./company-tab-ui";
import { useFetched } from "./use-fetched";
import styles from "@design/company-sanctions.module.css";

const failure = "Sankciju sarakstu pārbaudi neizdevās ielādēt.";

function Match({
  match,
  source,
}: {
  match: SanctionsMatch;
  source?: SanctionsSource;
}) {
  const { entry, subject } = match;
  const sure = confirmed(match);
  return (
    <li className={styles.match}>
      <div className={styles.head}>
        <div className={tab.main}>
          <p className={tab.name}>{entry.name}</p>
          {/* A UR link names the role in the facts; the company itself needs no line. */}
          {match.strength !== "register_link" && subject.role !== "company" && (
            <p className={tab.sub}>
              {subject.role_label}: {subject.name}
              {match.matched_name && match.matched_name !== entry.name && (
                <> · sakrīt ar „{match.matched_name}”</>
              )}
            </p>
          )}
        </div>
        <Chip tone={sure ? "alert" : "warn"}>{matchLabel(match)}</Chip>
      </div>
      <p className={styles.strength}>{strengthText(match)}</p>
      <dl className={styles.facts}>
        {entryFacts(entry, source).map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {entry.url && (
        <p className={styles.source}>
          <a href={entry.url} target="_blank" rel="noreferrer">
            Oficiālais avots
            <ArrowUpRight size={11} aria-hidden="true" />
          </a>
        </p>
      )}
    </li>
  );
}

/** The company and its UR role holders screened against official sanctions lists. */
export default function CompanySanctions({ company }: { company: string }) {
  const { data, error, retry } = useFetched<Result>(
    `/api/v1/companies/${company}/sanctions`,
    failure,
  );
  const sources = new Map<string, SanctionsSource>(
    (data?.checked || []).map((source) => [source.key, source]),
  );
  const sure = data?.matches.filter(confirmed) || [];
  const possible = data?.matches.filter((m) => !confirmed(m)) || [];
  const lists = data?.checked.length || 0;
  const checkedLine = `pārbaudīt${plural(lists, "s", "i")} ${number(lists)} ${plural(lists, "saraksts", "saraksti")}`;
  return (
    <section
      className="company-sanctions"
      aria-labelledby="sanctions-title"
      aria-busy={!data && !error}
    >
      <TabTitle id="sanctions-title">Sankcijas</TabTitle>
      {!data && !error && <Status loading="Pārbaudām sankciju sarakstus…" />}
      {error && <Status error={error} onRetry={retry} />}
      {data && !data.available && (
        <Empty>Sankciju saraksti vēl nav importēti.</Empty>
      )}
      {data?.available && (
        <>
          {data.matches.length === 0 ? (
            <p className={styles.none}>Atbilstību nav · {checkedLine}</p>
          ) : (
            <Stats
              items={[
                sure.length > 0 && {
                  label: "Apstiprinātas atbilstības",
                  value: number(sure.length),
                },
                possible.length > 0 && {
                  label: "Iespējamas vārda sakritības",
                  value: number(possible.length),
                },
                { label: "Pārbaudīti saraksti", value: number(lists) },
              ]}
            />
          )}
          {sure.length > 0 && (
            <Block title="Apstiprinātas atbilstības">
              <ul className={styles.matches}>
                {sure.map((match) => (
                  <Match
                    key={`${match.entry.id}:${match.subject.role}:${match.subject.name}`}
                    match={match}
                    source={sources.get(match.entry.source)}
                  />
                ))}
              </ul>
            </Block>
          )}
          {possible.length > 0 && (
            <Block title="Iespējamas vārda sakritības">
              <ul className={styles.matches}>
                {possible.map((match) => (
                  <Match
                    key={`${match.entry.id}:${match.subject.role}:${match.subject.name}`}
                    match={match}
                    source={sources.get(match.entry.source)}
                  />
                ))}
              </ul>
            </Block>
          )}
          <AboutData>
            <p>
              Uzņēmums, iepriekšējie nosaukumi, amatpersonas, dalībnieki,
              akcionāri un patiesie labuma guvēji. Pārbaudīts pret:{" "}
              {checkedLists(data.checked)}
            </p>
            {!data.matches.length && (
              <p>Tas neapliecina, ka sankciju risku nav.</p>
            )}
            {data.counts.hidden > 0 && <p>{hiddenNote(data.counts.hidden)}</p>}
            {data.notes.map((note) => (
              <p key={note}>{note}</p>
            ))}
            <ul>
              {data.checked.map((source) => (
                <li key={source.key}>
                  <a href={source.url} target="_blank" rel="noreferrer">
                    {source.title}
                  </a>{" "}
                  · {source.publisher} · saraksta datums {listDate(source)} ·
                  kopija iegūta {listDate({ ...source, published_at: null })} ·{" "}
                  <a href={source.licence_url} target="_blank" rel="noreferrer">
                    {source.licence}
                  </a>
                </li>
              ))}
            </ul>
          </AboutData>
        </>
      )}
    </section>
  );
}
