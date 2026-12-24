"use client";

import { ArrowUpRight } from "lucide-react";
import { date, number, plural } from "../lib/format";
import {
  activityLines,
  allocationFor,
  barHeights,
  co2Bars,
  installationKinds,
  isCurrent,
  kilograms,
  kindLabel,
  matchLabel,
  permitFacts,
  permitNote,
  permitPlace,
  sectorLabel,
  statusText,
  statusTone,
  substanceLabel,
  tonnes,
  verifiedBars,
  wasteLabel,
  type Bar,
  type CompanyEnvironment as Result,
  type EnvironmentSource,
  type Installation,
  type Permit,
} from "../lib/environment";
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
} from "./company-tab-ui";
import { useFetched } from "./use-fetched";
import { useReveal } from "./use-reveal";
import styles from "@design/company-environment.module.css";

const failure = "Vides datus neizdevās ielādēt.";
const toneOf = { current: "ok", paused: "warn", ended: "quiet" } as const;

/** VVD permits and EU ETS / E-PRTR installations linked to this registration number. */
export default function CompanyEnvironment({ company }: { company: string }) {
  const { data, error, retry } = useFetched<Result>(
    `/api/v1/companies/${company}/environment`,
    failure,
  );
  const { count, more } = useReveal(6, 20);
  const sources = new Map<string, EnvironmentSource>(
    (data?.sources || []).map((source) => [source.key, source]),
  );
  // Permits in force come first; the rest keep the API's order.
  const permits = [...(data?.permits.items || [])].sort(
    (a, b) => Number(isCurrent(b)) - Number(isCurrent(a)),
  );
  const current = permits.filter((p) => isCurrent(p)).length;
  const ets = (data?.installations || []).filter((i) =>
    i.kind.startsWith("ets"),
  );
  const eprtr = (data?.installations || []).filter(
    (i) => i.kind === "eprtr_facility",
  );
  const noData =
    data?.available && !permits.length && !ets.length && !eprtr.length;
  return (
    <section
      className="company-environment"
      aria-labelledby="environment-title"
      aria-busy={!data && !error}
    >
      <TabTitle id="environment-title">Vide</TabTitle>
      {!data && !error && <Status loading="Ielādējam vides datus…" />}
      {error && <Status error={error} onRetry={retry} />}
      {data && !data.available && <Empty>Vides dati vēl nav importēti.</Empty>}
      {noData && <Empty>Nav atļauju un emisiju datu.</Empty>}
      {data?.available && !noData && (
        <>
          <Stats
            items={[
              permits.length > 0 && {
                label: "Atļaujas spēkā",
                value: number(current),
                hint:
                  data.permits.total > current
                    ? `no ${number(data.permits.total)}`
                    : undefined,
              },
              ets.length > 0 && {
                label: "ES ETS objekti",
                value: number(ets.length),
              },
              eprtr.length > 0 && {
                label: "E-PRTR objekti",
                value: number(eprtr.length),
              },
            ]}
          />
          {permits.length > 0 && (
            <Block title="Atļaujas un reģistrācijas">
              <ul className={tab.list}>
                {permits.slice(0, count).map((permit) => (
                  <PermitRow
                    key={permit.id}
                    permit={permit}
                    source={sources.get(permit.source)}
                  />
                ))}
              </ul>
              <More left={permits.length - count} onClick={more} />
            </Block>
          )}
          {ets.length > 0 && (
            <Block title="Siltumnīcefekta gāzu emisijas">
              <ul className={tab.list}>
                {ets.map((item) => (
                  <EtsRow key={item.id} item={item} />
                ))}
              </ul>
            </Block>
          )}
          {eprtr.length > 0 && (
            <Block title="Piesārņotāju izmeši un atkritumi">
              <ul className={tab.list}>
                {eprtr.map((item) => (
                  <EprtrRow key={item.id} item={item} />
                ))}
              </ul>
            </Block>
          )}
          <AboutData>
            {data.permits.total > permits.length && (
              <p>
                Rādītas {number(permits.length)} no {number(data.permits.total)}{" "}
                atļaujām.
              </p>
            )}
            {data.notes.map((note) => (
              <p key={note}>{note}</p>
            ))}
            {data.installations.length > 0 && (
              <ul>
                {data.installations.map((item) => (
                  <li key={item.id}>
                    {item.name || item.holder_name}:{" "}
                    {[
                      permitNote(item),
                      item.match_method &&
                        `sasaiste ar uzņēmumu — ${matchLabel(item.match_method)}`,
                      item.holder_name && item.name && item.holder_name,
                    ]
                      .filter(Boolean)
                      .join(" · ") || "sasaistīts pēc reģistrācijas numura"}
                    {item.emissions.releases.length > 8 &&
                      ` · vēl ${number(item.emissions.releases.length - 8)} ${plural(item.emissions.releases.length - 8, "viela", "vielas")} avotā`}
                  </li>
                ))}
              </ul>
            )}
            <ul>
              {data.sources.map((source) => (
                <li key={source.key}>
                  <a href={source.dataset_url} target="_blank" rel="noreferrer">
                    {source.title}
                  </a>{" "}
                  · {source.publisher} ·{" "}
                  {source.licence_id.replaceAll("-", " ")} · kopija iegūta{" "}
                  {date(source.acquired_at)}
                  {source.source_modified_at &&
                    `, avots atjaunināts ${date(source.source_modified_at)}`}
                  {source.labels.version &&
                    `, versija ${source.labels.version}`}
                </li>
              ))}
            </ul>
          </AboutData>
        </>
      )}
    </section>
  );
}

function PermitRow({
  permit,
  source,
}: {
  permit: Permit;
  source?: EnvironmentSource;
}) {
  const lines = activityLines(permit);
  const place = permitPlace(permit);
  const tone = toneOf[statusTone(permit)];
  return (
    <li className={tab.row}>
      <div className={tab.main}>
        <p className={`${tab.name} ${tone === "quiet" ? tab.muted : ""}`}>
          {source?.labels.family || source?.title}
        </p>
        <div className={`${tab.sub} ${tab.subline}`}>
          <span>
            {[
              `${permit.category || kindLabel(permit.kind)} ${permit.record_number}`,
              place,
            ]
              .filter(Boolean)
              .join(" · ")}
          </span>
          <Fold
            facts={[
              ...lines.map((line, index): [string, string] => [
                lines.length > 1 ? `Darbība ${index + 1}` : "Darbība",
                line,
              ]),
              ...permitFacts(permit, source),
            ]}
            links={
              permit.register_url && (
                <a href={permit.register_url} target="_blank" rel="noreferrer">
                  VVD reģistrā
                  <ArrowUpRight size={11} aria-hidden="true" />
                </a>
              )
            }
          />
        </div>
      </div>
      <div className={tab.end}>
        <Chip tone={tone}>
          <span className="sr-only">Statuss: </span>
          {statusText(permit)}
        </Chip>
        {permit.valid_until && isCurrent(permit) && (
          <small>līdz {date(permit.valid_until)}</small>
        )}
      </div>
    </li>
  );
}

function Bars({ bars, label }: { bars: Bar[]; label: string }) {
  const shown = barHeights(bars.slice(-14));
  return (
    <ol className={styles.bars} aria-label={label}>
      {shown.map((bar) => (
        <li
          key={bar.year}
          title={`${bar.year}: ${tonnes(bar.value)}`}
          style={{ ["--h" as string]: bar.height }}
        >
          <i aria-hidden="true" />
          <b>{String(bar.year).slice(2)}</b>
          <span className="sr-only">
            {bar.year}: {tonnes(bar.value)}
          </span>
        </li>
      ))}
    </ol>
  );
}

function Heading({ item }: { item: Installation }) {
  const years =
    item.first_year && item.last_year
      ? item.first_year === item.last_year
        ? String(item.last_year)
        : `${item.first_year}–${item.last_year}`
      : "";
  return (
    <>
      <p className={tab.name}>{item.name || item.holder_name}</p>
      <p className={tab.sub}>
        {[
          installationKinds[item.kind],
          sectorLabel(item.sector),
          item.site,
          years,
        ]
          .filter(Boolean)
          .join(" · ")}
      </p>
    </>
  );
}

function Figure({
  bars,
  label,
  total,
  note,
}: {
  bars: Bar[];
  label: string;
  total: string;
  note: string;
}) {
  return (
    <div className={styles.trend}>
      <Bars bars={bars} label={label} />
      <p className={styles.figure}>
        <strong>{total}</strong>
        <span>{note}</span>
      </p>
    </div>
  );
}

function EtsRow({ item }: { item: Installation }) {
  const bars = verifiedBars(item);
  const last = bars[bars.length - 1];
  const allocation = last ? allocationFor(item, last.year) : null;
  return (
    <li className={styles.installation}>
      <Heading item={item} />
      {last ? (
        <Figure
          bars={bars}
          label="Pārbaudītās emisijas pa gadiem, t CO₂e"
          total={`${tonnes(last.value)} CO₂e`}
          note={`${last.year}. gadā${
            allocation != null && allocation > 0
              ? `, bezmaksas kvotas ${tonnes(allocation)}`
              : ""
          }`}
        />
      ) : (
        <p className={tab.sub}>Pārbaudītu emisiju nav publicēts.</p>
      )}
    </li>
  );
}

function EprtrRow({ item }: { item: Installation }) {
  const bars = co2Bars(item);
  const last = bars[bars.length - 1];
  const { releases, transfers } = item.emissions;
  const facts: [string, string][] = [
    ...releases
      .slice(0, 8)
      .map((p): [string, string] => [
        substanceLabel(p.substance),
        `${p.medium === "air" ? "gaiss" : "ūdens"} ${p.year} · ${kilograms(p.value)}`,
      ]),
    ...(transfers.length
      ? [
          [
            `Atkritumu nodošana ${transfers[0].year}`,
            transfers
              .map((p) => `${wasteLabel(p).toLowerCase()} ${tonnes(p.value)}`)
              .join("; "),
          ] as [string, string],
        ]
      : []),
  ];
  return (
    <li className={styles.installation}>
      <Heading item={item} />
      {last && (
        <Figure
          bars={bars}
          label="CO₂ izmeši pa gadiem, t"
          total={`${tonnes(last.value)} CO₂`}
          note={`${last.year}. gadā`}
        />
      )}
      <Fold label="Izmeši un atkritumi" facts={facts} />
    </li>
  );
}
