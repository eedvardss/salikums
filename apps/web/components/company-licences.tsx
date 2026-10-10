"use client";

import { useEffect, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { number, plural } from "@/lib/format";
import {
  displayNumber,
  familySummary,
  kindLabel,
  licenceFacts,
  sourceCaption,
  statusDate,
  statusTone,
  type CompanyLicences as Result,
  type Licence,
  type LicenceSource,
} from "@/lib/licences";
import {
  AboutData,
  Block,
  Chip,
  Empty,
  Fold,
  More,
  Stats,
  Status,
  TabTitle,
  tab,
  useFetched,
} from "./company-tab-ui";

const failure = "Licenču datus neizdevās ielādēt.";
const MORE = 25;
const FIRST = 5;
const STEP = 10;
const toneOf = { current: "ok", paused: "warn", ended: "quiet" } as const;

function Entry({ item, source }: { item: Licence; source?: LicenceSource }) {
  const when = statusDate(item);
  const facts = licenceFacts(item, source);
  const lead = facts.find(([label]) => /veids|nozare|joma/i.test(label));
  return (
    <li className={tab.row}>
      <div className={tab.main}>
        <p className={tab.title}>
          {kindLabel(item.kind)} {displayNumber(item)}
        </p>
        <div className={`${tab.sub} ${tab.subline}`}>
          <span>
            {[source?.publisher, lead?.[1]].filter(Boolean).join(" · ")}
          </span>
          <Fold
            inline
            facts={[["Turētājs reģistrā", item.holder_name], ...facts]}
          />
        </div>
      </div>
      <div className={tab.end}>
        <Chip tone={toneOf[statusTone(item.status)]}>
          <span className="sr-only">Statuss: </span>
          {item.status_label}
        </Chip>
        {when && <small>{when}</small>}
      </div>
    </li>
  );
}

/** Licences and registrations held under this exact registration number. */
export default function CompanyLicences({ company }: { company: string }) {
  const first = useFetched<Result>(
    `/api/v1/companies/${company}/licences`,
    failure,
  );
  const data = first.data;
  // Records loaded beyond the first page of a source, and the source being loaded.
  const [more, setMore] = useState<Record<string, Licence[]>>({});
  const [shown, setShown] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    setMore({});
    setShown({});
  }, [company]);

  async function reveal(key: string, loaded: number, total: number) {
    const count = shown[key] ?? FIRST;
    if (count < loaded) {
      setShown((current) => ({ ...current, [key]: count + STEP }));
      return;
    }
    if (loaded >= total) return;
    setLoading(key);
    setError("");
    try {
      const response = await fetch(
        `/api/v1/companies/${company}/licences?source=${encodeURIComponent(key)}&offset=${loaded}&limit=${MORE}`,
      );
      if (!response.ok) throw new Error(failure);
      const result = (await response.json()) as Result;
      setMore((current) => ({
        ...current,
        [key]: [...(current[key] || []), ...result.items],
      }));
      setShown((current) => ({ ...current, [key]: count + STEP }));
    } catch {
      setError(failure);
    } finally {
      setLoading("");
    }
  }

  const sources = new Map<string, LicenceSource>(
    (data?.sources || []).map((source) => [source.key, source]),
  );
  const publishers = [...new Set(data?.sources.map((s) => s.publisher))];
  const tally = { current: 0, paused: 0, ended: 0 };
  for (const family of data?.families || [])
    for (const s of family.statuses) tally[statusTone(s.status)] += s.count;
  return (
    <section
      className="company-licences"
      aria-labelledby="licences-title"
      aria-busy={!data && !first.error}
    >
      <TabTitle id="licences-title">Licences</TabTitle>
      {!data && !first.error && <Status loading="Ielādējam licenču datus…" />}
      {first.error && <Status error={first.error} onRetry={first.retry} />}
      {data && !data.available && (
        <Empty>Licenču un reģistrāciju dati vēl nav importēti.</Empty>
      )}
      {data?.available && (
        <>
          {data.families.length > 0 ? (
            <>
              <Stats
                items={[
                  { label: "Spēkā", value: number(tally.current) },
                  tally.paused > 0 && {
                    label: "Apturētas",
                    value: number(tally.paused),
                  },
                  tally.ended > 0 && {
                    label: "Beigušās vai anulētas",
                    value: number(tally.ended),
                  },
                ]}
              />
              {data.families.map((family) => {
                const source = sources.get(family.source);
                const items = [
                  ...data.items.filter((item) => item.source === family.source),
                  ...(more[family.source] || []),
                ];
                const count = Math.min(
                  shown[family.source] ?? FIRST,
                  items.length,
                );
                return (
                  <Block
                    key={family.source}
                    title={source?.labels.family || source?.title}
                    aside={family.total > 1 ? familySummary(family) : undefined}
                    label={source?.labels.family || family.source}
                  >
                    <ul className={tab.list}>
                      {items.slice(0, count).map((item) => (
                        <Entry key={item.id} item={item} source={source} />
                      ))}
                    </ul>
                    <More
                      left={family.total - count}
                      busy={loading === family.source}
                      onClick={() =>
                        reveal(family.source, items.length, family.total)
                      }
                    />
                  </Block>
                );
              })}
            </>
          ) : (
            <Empty>Nav licenču un reģistrāciju.</Empty>
          )}
          {error && <Status error={error} />}
          <AboutData>
            <p>
              Oficiālo reģistru ieraksti, kuros iestāde norādījusi šo
              reģistrācijas numuru. Statuss un datumi rādīti tā, kā tos publicē
              iestāde.
            </p>
            {!data.families.length && (
              <p>
                Importētajos reģistros ({publishers.join(", ")}) ar šo
                reģistrācijas numuru ierakstu nav.
              </p>
            )}
            {data.notes.map((note) => (
              <p key={note}>{note}</p>
            ))}
            <ul>
              {data.sources.map((source) => (
                <li key={source.key}>
                  <a href={source.dataset_url} target="_blank" rel="noreferrer">
                    {source.title}
                    <ArrowUpRight size={11} aria-hidden="true" />
                  </a>{" "}
                  · {source.publisher} · {source.licence_id} ·{" "}
                  {number(source.row_count)}{" "}
                  {plural(source.row_count, "ieraksts", "ieraksti")} ·{" "}
                  {sourceCaption(source)}
                </li>
              ))}
            </ul>
          </AboutData>
        </>
      )}
    </section>
  );
}
