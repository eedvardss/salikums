"use client";

import { useEffect, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { date, number, plural } from "@/lib/format";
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
} from "@/lib/environment";
import styles from "./company-environment.module.css";

const failure = "Vides datus neizdevās ielādēt.";

/** VVD permits and EU ETS / E-PRTR installations linked to this registration number. */
export default function CompanyEnvironment({ company }: { company: string }) {
  const [data, setData] = useState<Result | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    setBusy(true);
    setError("");
    fetch(`/api/v1/companies/${company}/environment`, { signal: abort.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error(failure);
        return response.json() as Promise<Result>;
      })
      .then((result) => {
        if (!abort.signal.aborted) setData(result);
      })
      .catch(() => {
        if (!abort.signal.aborted) setError(failure);
      })
      .finally(() => {
        if (!abort.signal.aborted) setBusy(false);
      });
    return () => abort.abort();
  }, [company, attempt]);

  const sources = new Map<string, EnvironmentSource>(
    (data?.sources || []).map((source) => [source.key, source]),
  );
  const permits = data?.permits.items || [];
  const current = permits.filter((p) => isCurrent(p));
  const past = permits.filter((p) => !isCurrent(p));
  const ets = (data?.installations || []).filter((i) =>
    i.kind.startsWith("ets"),
  );
  const eprtr = (data?.installations || []).filter(
    (i) => i.kind === "eprtr_facility",
  );
  return (
    <section
      className={styles.environment}
      aria-labelledby="environment-title"
      aria-busy={busy}
    >
      <div className="section-title">
        <h2 id="environment-title">Vide</h2>
        {data?.available && (
          <span>
            {number(data.permits.total)}{" "}
            {plural(data.permits.total, "atļauja", "atļaujas")} ·{" "}
            {number(data.installations.length)}{" "}
            {plural(data.installations.length, "objekts", "objekti")}
          </span>
        )}
      </div>
      {busy && !data && (
        <p role="status" className="empty-inline">
          Ielādējam vides datus…
        </p>
      )}
      {error && (
        <p role="alert" className="empty-inline">
          {error}{" "}
          <button
            className="text-action"
            onClick={() => setAttempt((n) => n + 1)}
          >
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      {data && !data.available && (
        <p className="empty-inline">Vides dati vēl nav importēti.</p>
      )}
      {data?.available && (
        <>
          <div className={styles.block}>
            <h3>
              Atļaujas un reģistrācijas
              {permits.length > 0 && (
                <span>
                  {" "}
                  · spēkā {number(current.length)}
                  {data.permits.total > permits.length &&
                    `, rādītas ${number(permits.length)} no ${number(data.permits.total)}`}
                </span>
              )}
            </h3>
            {permits.length ? (
              <>
                <ul className={styles.permits}>
                  {current.map((permit) => (
                    <PermitRow
                      key={permit.id}
                      permit={permit}
                      source={sources.get(permit.source)}
                    />
                  ))}
                </ul>
                {past.length > 0 && (
                  <details className={styles.past}>
                    <summary>
                      Beigušās, atceltās un apturētās ({number(past.length)})
                    </summary>
                    <ul className={styles.permits}>
                      {past.map((permit) => (
                        <PermitRow
                          key={permit.id}
                          permit={permit}
                          source={sources.get(permit.source)}
                        />
                      ))}
                    </ul>
                  </details>
                )}
              </>
            ) : (
              <p className="empty-inline">
                Importētajos VVD reģistros ar šo reģistrācijas numuru atļauju
                nav.
              </p>
            )}
          </div>
          {ets.length > 0 && (
            <div className={styles.block}>
              <h3>Siltumnīcefekta gāzu emisijas (ES ETS)</h3>
              <ul className={styles.installations}>
                {ets.map((item) => (
                  <EtsRow key={item.id} item={item} />
                ))}
              </ul>
            </div>
          )}
          {eprtr.length > 0 && (
            <div className={styles.block}>
              <h3>Piesārņotāju izmeši un atkritumi (E-PRTR)</h3>
              <ul className={styles.installations}>
                {eprtr.map((item) => (
                  <EprtrRow key={item.id} item={item} />
                ))}
              </ul>
            </div>
          )}
          {!ets.length && !eprtr.length && (
            <p className="empty-inline">
              ES ETS un E-PRTR datos šim uzņēmumam objektu nav.
            </p>
          )}
          <details className="registry-source">
            <summary>Par datiem</summary>
            {data.notes.map((note) => (
              <p key={note}>{note}</p>
            ))}
            <ul className={styles.sources}>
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
          </details>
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
  const facts = permitFacts(permit, source);
  return (
    <li className={styles.permit}>
      <div className={styles.head}>
        <div className={styles.title}>
          <h4>{source?.labels.family || source?.title}</h4>
          <p>
            {permit.category || kindLabel(permit.kind)} {permit.record_number}
          </p>
        </div>
        <p className={styles.status} data-tone={statusTone(permit)}>
          <span className="sr-only">Statuss: </span>
          {statusText(permit)}
        </p>
      </div>
      {place && <p className={styles.place}>{place}</p>}
      {lines.length > 0 && (
        <details className={styles.activities}>
          <summary>
            {lines.length === 1
              ? lines[0]
              : `${number(lines.length)} ${plural(lines.length, "darbība", "darbības")}: ${lines[0]}`}
          </summary>
          {lines.length > 1 && (
            <ul>
              {lines.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          )}
        </details>
      )}
      <p className={styles.dates}>
        {facts.map(([label, value]) => (
          <span key={label}>
            {label} {value}
          </span>
        ))}
        {permit.register_url && (
          <a href={permit.register_url} target="_blank" rel="noreferrer">
            VVD reģistrā
            <ArrowUpRight size={11} aria-hidden="true" />
          </a>
        )}
      </p>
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
    <div className={styles.head}>
      <div className={styles.title}>
        <h4>{item.name || item.holder_name}</h4>
        <p>
          {[installationKinds[item.kind], sectorLabel(item.sector), item.site]
            .filter(Boolean)
            .join(" · ")}
        </p>
      </div>
      {years && <p className={styles.years}>{years}</p>}
    </div>
  );
}

function MatchNote({ item }: { item: Installation }) {
  const note = permitNote(item);
  return (
    <p className={styles.match}>
      {[
        note,
        item.match_method &&
          `Sasaiste ar uzņēmumu: ${matchLabel(item.match_method)}`,
        item.holder_name && item.name && item.holder_name,
      ]
        .filter(Boolean)
        .join(" · ")}
    </p>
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
        <div className={styles.trend}>
          <Bars bars={bars} label="Pārbaudītās emisijas pa gadiem, t CO₂e" />
          <p className={styles.figure}>
            <strong>{tonnes(last.value)} CO₂e</strong>
            <span>
              {last.year}. gadā
              {allocation != null && allocation > 0
                ? `, bezmaksas kvotas ${tonnes(allocation)}`
                : ""}
            </span>
          </p>
        </div>
      ) : (
        <p className={styles.place}>Pārbaudītu emisiju nav publicēts.</p>
      )}
      <MatchNote item={item} />
    </li>
  );
}

function EprtrRow({ item }: { item: Installation }) {
  const bars = co2Bars(item);
  const last = bars[bars.length - 1];
  const { releases, transfers } = item.emissions;
  return (
    <li className={styles.installation}>
      <Heading item={item} />
      {last && (
        <div className={styles.trend}>
          <Bars bars={bars} label="CO₂ izmeši pa gadiem, t" />
          <p className={styles.figure}>
            <strong>{tonnes(last.value)} CO₂</strong>
            <span>{last.year}. gadā</span>
          </p>
        </div>
      )}
      {releases.length > 0 && (
        <table className={styles.table}>
          <caption className="sr-only">Pēdējie ziņotie izmeši</caption>
          <thead>
            <tr>
              <th scope="col">Viela</th>
              <th scope="col">Kur</th>
              <th scope="col">Gads</th>
              <th scope="col">Daudzums</th>
            </tr>
          </thead>
          <tbody>
            {releases.slice(0, 8).map((p) => (
              <tr key={`${p.medium}-${p.substance}`}>
                <td>{substanceLabel(p.substance)}</td>
                <td>{p.medium === "air" ? "Gaiss" : "Ūdens"}</td>
                <td>{p.year}</td>
                <td>{kilograms(p.value)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {releases.length > 8 && (
        <p className={styles.place}>
          Vēl {number(releases.length - 8)}{" "}
          {plural(releases.length - 8, "viela", "vielas")} avotā.
        </p>
      )}
      {transfers.length > 0 && (
        <p className={styles.place}>
          Atkritumu nodošana {transfers[0].year}. gadā:{" "}
          {transfers
            .map((p) => `${wasteLabel(p).toLowerCase()} ${tonnes(p.value)}`)
            .join("; ")}
        </p>
      )}
      <MatchNote item={item} />
    </li>
  );
}
