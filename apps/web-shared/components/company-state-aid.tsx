"use client";

import { ArrowUpRight } from "lucide-react";
import { date, money, number, plural } from "../lib/format";
import {
  aidFacts,
  institutionTitle,
  programmeTitle,
  projectTitle,
  registerUrl,
  yearBars,
  type AidItem,
  type StateAid,
} from "../lib/state-aid";
import {
  AboutData,
  Block,
  Empty,
  Fold,
  More,
  Stats,
  Status,
  TabTitle,
  tab,
} from "./company-tab-ui";
import { useFetched } from "./use-fetched";
import { useReveal } from "./use-reveal";
import styles from "@design/company-state-aid.module.css";

const failure = "Valsts atbalsta datus neizdevās ielādēt.";

function Item({ item }: { item: AidItem }) {
  const project = projectTitle(item);
  return (
    <li className={tab.row}>
      <div className={tab.main}>
        <p className={tab.name}>{item.institution_short || item.institution}</p>
        <p className={tab.sub}>
          {[programmeTitle(item.programme), ...aidFacts(item)].join(" · ")}
        </p>
        {project && <Fold label="Projekts" facts={[["Projekts", project]]} />}
      </div>
      <div className={tab.end}>
        <span>{money(item.amount)}</span>
        <small>{date(item.assigned_on)}</small>
      </div>
    </li>
  );
}

/** De minimis aid: what each provider granted, by programme and year, from the Finance Ministry register. */
export default function CompanyStateAid({ company }: { company: string }) {
  const { data, error, retry } = useFetched<StateAid>(
    `/api/v1/companies/${company}/state-aid`,
    failure,
  );
  const { count, more } = useReveal(8, 20);
  const bars = data ? yearBars(data.years) : [];
  const source = data?.source;
  return (
    <section className="company-state-aid" aria-labelledby="state-aid-title">
      <TabTitle id="state-aid-title">Valsts atbalsts</TabTitle>
      {error && <Status error={error} onRetry={retry} />}
      {!data && !error && <Status loading="Ielādējam valsts atbalsta datus…" />}
      {data && !data.available && (
        <Empty>De minimis atbalsta dati vēl nav importēti.</Empty>
      )}
      {data?.available && data.total === 0 && (
        <Empty>Nav de minimis atbalsta ierakstu.</Empty>
      )}
      {data?.available && data.total > 0 && (
        <>
          <Stats
            items={[
              {
                label: "Piešķirtais atbalsts",
                value: money(Math.round(data.amount)),
              },
              { label: "Ieraksti", value: number(data.total) },
              {
                label: "Pēdējais piešķīrums",
                value: date(data.latest_assigned_on),
              },
            ]}
          />
          <ul className={tab.list} aria-label="Atbalsta ieraksti">
            {data.items.slice(0, count).map((item) => (
              <Item key={item.id} item={item} />
            ))}
          </ul>
          <More left={data.items.length - count} onClick={more} />
          {bars.length > 1 && (
            <Block title="Pa gadiem">
              <ol className={styles.years}>
                {bars.map((bar) => (
                  <li
                    key={bar.year}
                    title={`${number(bar.records)} ${plural(bar.records, "ieraksts", "ieraksti")}`}
                  >
                    <span>{bar.year}</span>
                    <span className={styles.track}>
                      <i style={{ width: `${bar.width}%` }} />
                    </span>
                    <b>{money(Math.round(bar.amount))}</b>
                  </li>
                ))}
              </ol>
            </Block>
          )}
          <details className={styles.groups}>
            <summary>
              <span>Pēc piešķīrēja un programmas</span>
            </summary>
            {data.institutions.map((group) => (
              <div key={group.institution} className={styles.group}>
                <div className={styles.groupHead}>
                  <strong>{institutionTitle(group)}</strong>
                  <span>{money(Math.round(group.amount))}</span>
                </div>
                <ul className={tab.list} data-dense>
                  {group.programmes.map((p) => (
                    <li className={tab.row} key={p.programme ?? ""}>
                      <p className={tab.sub}>{programmeTitle(p.programme)}</p>
                      <div className={tab.end}>
                        <span>{money(Math.round(p.amount))}</span>
                        <small>
                          {number(p.records)}{" "}
                          {plural(p.records, "ieraksts", "ieraksti")}
                        </small>
                      </div>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </details>
          <AboutData>
            <p>
              De minimis atbalsts, ko atbalsta sniedzēji piešķīruši šim
              uzņēmumam kārtējā un divos iepriekšējos fiskālajos gados.
            </p>
            {data.items.length < data.total && (
              <p>
                Rādīti jaunākie {number(data.items.length)} no{" "}
                {number(data.total)} ierakstiem.
              </p>
            )}
            {data.notes.map((note) => (
              <p key={note}>{note}</p>
            ))}
            {source && (
              <p>
                <a href={source.dataset_url} target="_blank" rel="noreferrer">
                  {source.title}
                </a>{" "}
                · {source.publisher} · {source.licence_id} · reģistra eksports{" "}
                {date(source.source_modified_at || source.acquired_at)}
                {source.latest_assigned_on &&
                  `, jaunākais piešķīrums ${date(source.latest_assigned_on)}`}
                .
              </p>
            )}
            <p>
              <a href={registerUrl} target="_blank" rel="noreferrer">
                Pārbaudīt Finanšu ministrijas meklētājā
                <ArrowUpRight size={11} aria-hidden="true" />
              </a>
            </p>
          </AboutData>
        </>
      )}
    </section>
  );
}
