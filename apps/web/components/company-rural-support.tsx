"use client";

import { useEffect, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { date, money, number, plural } from "@/lib/format";
import {
  fundGroups,
  periodBars,
  portalUrl,
  type FisheriesProject,
  type RuralSupport,
} from "@/lib/rural-support";
import styles from "./company-rural-support.module.css";

const failure = "Lauku atbalsta datus neizdevās ielādēt.";
const projectsShown = 8;

function Project({ project }: { project: FisheriesProject }) {
  const years = [
    ...new Set(
      [project.project_start, project.project_end]
        .filter(Boolean)
        .map((d) => (d as string).slice(0, 4)),
    ),
  ];
  return (
    <li>
      <div>
        <strong>{project.measure_name || project.title || "Projekts"}</strong>
        {project.measure_name && project.title && (
          <small className={styles.clamp}>{project.title}</small>
        )}
        <small>
          {[years.join("–"), project.location].filter(Boolean).join(" · ")}
        </small>
      </div>
      <span>{money(Math.round(project.public_funding ?? 0))}</span>
    </li>
  );
}

/** LAD rural and fisheries support: paid amounts by period, fund and measure. */
export default function CompanyRuralSupport({ company }: { company: string }) {
  const [data, setData] = useState<RuralSupport | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [allProjects, setAllProjects] = useState(false);
  useEffect(() => {
    const abort = new AbortController();
    setError("");
    fetch(`/api/v1/companies/${company}/rural-support`, {
      signal: abort.signal,
    })
      .then(async (response) => {
        if (!response.ok) throw new Error(failure);
        return (await response.json()) as RuralSupport;
      })
      .then((result) => {
        if (!abort.signal.aborted) setData(result);
      })
      .catch(() => {
        if (!abort.signal.aborted) setError(failure);
      });
    return () => abort.abort();
  }, [company, attempt]);

  const bars = data ? periodBars(data.years, data.sources) : [];
  const funds = data ? fundGroups(data.measures) : [];
  const projects = data?.fisheries.items ?? [];
  const sources = data?.sources.filter((s) => s.row_count) ?? [];
  return (
    <section className={styles.support} aria-labelledby="rural-support-title">
      <div className="section-title">
        <h2 id="rural-support-title">Lauku atbalsts</h2>
        {data?.available && data.total > 0 && (
          <span>
            {number(data.total)} {plural(data.total, "ieraksts", "ieraksti")}
          </span>
        )}
      </div>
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
      {!data && !error && (
        <p role="status" className="empty-inline">
          Ielādējam lauku atbalsta datus…
        </p>
      )}
      {data && !data.available && (
        <p className="empty-inline">Lauku atbalsta dati vēl nav importēti.</p>
      )}
      {data?.available && data.total === 0 && (
        <p className="empty-inline">
          LAD publicētajos atbalsta saņēmēju sarakstos šim uzņēmumam ierakstu
          nav.
        </p>
      )}
      {data?.available && data.total > 0 && (
        <>
          <p className={styles.intro}>
            Lauksaimniecības un zivsaimniecības atbalsts, ko LAD publicējis
            saņēmējam ar šī uzņēmuma nosaukumu un pašvaldību. Tas ir atsevišķs
            no ES fondu projektiem un iepirkumiem.
          </p>
          {bars.length > 0 && (
            <div className={styles.block}>
              <h3>Izmaksātais atbalsts pa periodiem</h3>
              <ol
                className={styles.bars}
                aria-label="Izmaksātais atbalsts, EUR"
              >
                {bars.map((bar) => (
                  <li
                    key={bar.key}
                    title={`${bar.title}: ES ${money(bar.eu)}, valsts ${money(bar.national)}`}
                  >
                    <b>{money(Math.round(bar.total))}</b>
                    <span className={styles.track}>
                      <i
                        className={styles.national}
                        style={{ height: `${bar.nationalHeight}%` }}
                      />
                      <i
                        className={styles.eu}
                        style={{ height: `${bar.euHeight}%` }}
                      />
                    </span>
                    <small>
                      {bar.label}
                      <br />
                      {bar.caption}
                    </small>
                  </li>
                ))}
              </ol>
              <p className={styles.legend}>
                <span className={styles.eu} /> ES daļa{" "}
                <span className={styles.national} /> valsts daļa
              </p>
            </div>
          )}
          {funds.length > 0 && (
            <div className={styles.block}>
              <h3>Pa fondiem un pasākumiem</h3>
              {funds.map((group) => (
                <div key={group.fund} className={styles.fund}>
                  <div className={styles.fundHead}>
                    <strong>{group.label}</strong>
                    <span>{money(Math.round(group.total))}</span>
                  </div>
                  <ul className={styles.measures}>
                    {group.measures.map((measure) => (
                      <li key={measure.code}>
                        <span>{measure.name}</span>
                        <span>
                          {money(Math.round(measure.total))}
                          {measure.national > 0 && (
                            <small>
                              ES {money(Math.round(measure.eu))} · valsts{" "}
                              {money(Math.round(measure.national))}
                            </small>
                          )}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          )}
          {projects.length > 0 && (
            <div className={styles.block}>
              <h3>
                Zivsaimniecība · apstiprinātie projekti
                <span className={styles.count}>
                  {number(data.fisheries.count)}{" "}
                  {plural(data.fisheries.count, "projekts", "projekti")} ·{" "}
                  {money(Math.round(data.fisheries.public_funding ?? 0))}
                </span>
              </h3>
              <p className={styles.note}>
                Apstiprināto projektu publiskais finansējums, nevis izmaksātā
                summa.
              </p>
              <ul className={styles.projects}>
                {(allProjects
                  ? projects
                  : projects.slice(0, projectsShown)
                ).map((project) => (
                  <Project key={project.id} project={project} />
                ))}
              </ul>
              {projects.length > projectsShown && (
                <button
                  className="text-action"
                  onClick={() => setAllProjects((v) => !v)}
                >
                  {allProjects
                    ? "Rādīt mazāk"
                    : `Rādīt visus (${number(projects.length)})`}
                </button>
              )}
            </div>
          )}
          <details className="registry-source">
            <summary>Par datiem</summary>
            {data.notes.map((note) => (
              <p key={note}>{note}</p>
            ))}
            <ul className={styles.sources}>
              {sources.map((source) => (
                <li key={source.key}>
                  <a href={source.dataset_url} target="_blank" rel="noreferrer">
                    {source.title}
                  </a>{" "}
                  · {source.publisher} · {source.licence_id} ·{" "}
                  {source.period_label}
                  {source.partial && ` (līdz ${date(source.period_end)})`} ·
                  avota datne {date(source.source_modified_at)}, kopija{" "}
                  {date(source.acquired_at)}
                </li>
              ))}
            </ul>
            <p>
              <a href={portalUrl} target="_blank" rel="noreferrer">
                Pārbaudīt LAD saņēmēju meklētājā
                <ArrowUpRight size={11} aria-hidden="true" />
              </a>
            </p>
          </details>
        </>
      )}
    </section>
  );
}
