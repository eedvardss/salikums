"use client";

import { useEffect, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { date, number, plural } from "@/lib/format";
import {
  hasTrend,
  linkLabel,
  monthLabel,
  portalLabel,
  salarySpan,
  vacancySalary,
  vacancyTerms,
  vacancyTitle,
  type CompanyVacancies as Result,
  type Vacancy,
} from "@/lib/vacancies";
import styles from "./company-vacancies.module.css";

const failure = "Vakances neizdevās ielādēt.";
const firstRows = 8;

function Row({ item, labelled = true }: { item: Vacancy; labelled?: boolean }) {
  const salary = vacancySalary(item);
  const terms = vacancyTerms(item);
  const title = vacancyTitle(item.title);
  const link = labelled ? linkLabel(item) : "";
  return (
    <li className={styles.row}>
      <div className={styles.main}>
        <h3>
          {item.url ? (
            <a href={item.url} target="_blank" rel="noreferrer">
              {title}
              <ArrowUpRight size={12} aria-hidden="true" />
            </a>
          ) : (
            title
          )}
        </h3>
        <p className={styles.meta}>
          <span className={styles.portal}>{portalLabel(item.portal)}</span>
          {[item.location, terms].filter(Boolean).join(" · ")}
          {link && <span className={styles.link}>{link}</span>}
        </p>
      </div>
      <div className={styles.side}>
        <strong>{salary || "Alga nav norādīta"}</strong>
        <span>
          {item.valid_until && <>līdz {date(item.valid_until)}</>}
          {item.posted_on && item.valid_until && " · "}
          {item.posted_on && <>izsludināta {date(item.posted_on)}</>}
        </span>
      </div>
    </li>
  );
}

/** Open vacancies of this employer and the open count at each month's last import. */
export default function CompanyVacancies({ company }: { company: string }) {
  const [data, setData] = useState<Result | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [all, setAll] = useState(false);
  useEffect(() => {
    const abort = new AbortController();
    setBusy(true);
    setError("");
    fetch(`/api/v1/companies/${company}/vacancies`, { signal: abort.signal })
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

  const items = data?.items || [];
  const brokered = data?.intermediated;
  const shown = all ? items : items.slice(0, firstRows);
  const span = salarySpan(items);
  const csp = data?.sources.find((source) => source.key === "csp:vacancies");
  const chart = (data?.history || []).map((point) => ({
    ...point,
    label: monthLabel(point.month),
  }));
  return (
    <section
      className={styles.vacancies}
      aria-labelledby="vacancies-title"
      aria-busy={busy}
    >
      <div className="section-title">
        <h2 id="vacancies-title">Vakances</h2>
        {data?.available && (
          <span>
            {number(data.open_count)}{" "}
            {plural(data.open_count, "atvērta vakance", "atvērtas vakances")}
            {span && <> · alga {span}</>}
          </span>
        )}
      </div>
      {busy && !data && (
        <p role="status" className="empty-inline">
          Ielādējam vakances…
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
        <p className="empty-inline">Vakanču dati vēl nav importēti.</p>
      )}
      {data?.available && (
        <>
          {items.length ? (
            <ul className={styles.list}>
              {shown.map((item) => (
                <Row key={item.id} item={item} />
              ))}
            </ul>
          ) : (
            <p className="empty-inline">
              Šim uzņēmumam šobrīd atvērtu vakanču nav.
            </p>
          )}
          {items.length > firstRows && (
            <button className="text-action" onClick={() => setAll(!all)}>
              {all
                ? "Rādīt mazāk"
                : items.length < data.open_count
                  ? `Rādīt ${number(items.length)} jaunākās no ${number(data.open_count)}`
                  : `Rādīt visas ${number(data.open_count)} vakances`}
            </button>
          )}
          {brokered && brokered.count > 0 && (
            <details className={styles.brokered}>
              <summary>
                Starpniecības sludinājumi · {number(brokered.count)}
              </summary>
              <p className={styles.note}>
                Personāla atlases starpnieka sludinājumi, kuros darba devējs nav
                nosaukts. Tie nav ieskaitīti šī uzņēmuma vakanču skaitā.
              </p>
              <ul className={styles.list}>
                {brokered.items.map((item) => (
                  <Row key={item.id} item={item} labelled={false} />
                ))}
              </ul>
            </details>
          )}
          {csp && (
            <p className={styles.attribution}>
              Avots:{" "}
              <a href={csp.dataset_url} target="_blank" rel="noreferrer">
                Centrālā statistikas pārvalde
              </a>
              ,{" "}
              <a
                href={
                  csp.licence_url ||
                  "https://creativecommons.org/licenses/by/4.0/"
                }
                target="_blank"
                rel="noreferrer"
              >
                CC BY 4.0
              </a>{" "}
              · dati uz {date(csp.source_modified_at || csp.acquired_at)}
            </p>
          )}
          {hasTrend(data.history) && (
            <figure className={styles.trend}>
              <figcaption>Atvērto vakanču skaits pa mēnešiem</figcaption>
              <div
                className={styles.plot}
                role="img"
                aria-label={`Atvērto vakanču skaits pa mēnešiem: ${chart
                  .map((point) => `${point.label} ${point.open_vacancies}`)
                  .join(", ")}`}
              >
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={chart}
                    margin={{ top: 6, right: 8, bottom: 0, left: 0 }}
                  >
                    <CartesianGrid vertical={false} stroke="#e9eeeb" />
                    <XAxis
                      dataKey="label"
                      tickLine={false}
                      axisLine={false}
                      minTickGap={16}
                      tick={{ fontSize: 11, fill: "#78817c" }}
                    />
                    <YAxis
                      width={32}
                      allowDecimals={false}
                      tickLine={false}
                      axisLine={false}
                      tick={{ fontSize: 11, fill: "#78817c" }}
                    />
                    <Tooltip
                      isAnimationActive={false}
                      cursor={{ fill: "#f1f4f2" }}
                      formatter={(value) => [value, "Atvērtas vakances"]}
                      labelFormatter={(label) => String(label)}
                    />
                    <Bar
                      dataKey="open_vacancies"
                      fill="#1d6653"
                      maxBarSize={28}
                      isAnimationActive={false}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <p className={styles.note}>
                {csp
                  ? "Sludinājumi, kas bija redzami mēneša pēdējā novērošanas dienā (kopš 2025. gada augusta)."
                  : "Vakanču skaits pēdējā datu kopijā katrā mēnesī."}
              </p>
            </figure>
          )}
          <details className="registry-source">
            <summary>Par datiem</summary>
            {data.notes.map((note) => (
              <p key={note}>{note}</p>
            ))}
            {data.sources.map((source) => (
              <p key={source.key}>
                <a href={source.dataset_url} target="_blank" rel="noreferrer">
                  {source.title}
                </a>{" "}
                · {source.publisher} · {source.licence_id} ·{" "}
                {source.key === "csp:vacancies"
                  ? `dati uz ${date(source.source_modified_at || source.acquired_at)}`
                  : `kopija iegūta ${date(source.acquired_at)}`}
              </p>
            ))}
          </details>
        </>
      )}
    </section>
  );
}
