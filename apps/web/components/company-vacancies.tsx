"use client";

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
import { date, number } from "@/lib/format";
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
import {
  AboutData,
  Block,
  Empty,
  More,
  Stats,
  Status,
  TabTitle,
  tab,
  useFetched,
  useReveal,
} from "./company-tab-ui";
import styles from "./company-vacancies.module.css";

const failure = "Vakances neizdevās ielādēt.";

function Row({ item, labelled = true }: { item: Vacancy; labelled?: boolean }) {
  const salary = vacancySalary(item);
  const terms = vacancyTerms(item);
  const title = vacancyTitle(item.title);
  const method = labelled ? linkLabel(item) : "";
  return (
    <li className={tab.row}>
      <div className={tab.main}>
        <p className={tab.title}>
          {item.url ? (
            <a href={item.url} target="_blank" rel="noreferrer">
              {title}
              <ArrowUpRight size={12} aria-hidden="true" />
            </a>
          ) : (
            title
          )}
        </p>
        <p className={tab.sub}>
          {[
            portalLabel(item.portal),
            item.location,
            terms,
            item.posted_on && `izsludināta ${date(item.posted_on)}`,
          ]
            .filter(Boolean)
            .join(" · ")}
          {method && <span className={styles.method}> · {method}</span>}
        </p>
      </div>
      <div className={tab.end}>
        {salary ? (
          <span>{salary}</span>
        ) : (
          <span className={tab.muted}>Alga nav norādīta</span>
        )}
        {item.valid_until && <small>līdz {date(item.valid_until)}</small>}
      </div>
    </li>
  );
}

function List({
  items,
  labelled,
  first = 6,
}: {
  items: Vacancy[];
  labelled?: boolean;
  first?: number;
}) {
  const { count, more } = useReveal(first, 20);
  return (
    <>
      <ul className={tab.list}>
        {items.slice(0, count).map((item) => (
          <Row key={item.id} item={item} labelled={labelled} />
        ))}
      </ul>
      <More left={items.length - count} onClick={more} />
    </>
  );
}

/** Open vacancies of this employer and the open count at each month's last import. */
export default function CompanyVacancies({ company }: { company: string }) {
  const { data, error, retry } = useFetched<Result>(
    `/api/v1/companies/${company}/vacancies`,
    failure,
  );
  const items = data?.items || [];
  const brokered = data?.intermediated;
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
      aria-busy={!data && !error}
    >
      <TabTitle id="vacancies-title">Vakances</TabTitle>
      {!data && !error && <Status loading="Ielādējam vakances…" />}
      {error && <Status error={error} onRetry={retry} />}
      {data && !data.available && (
        <Empty>Vakanču dati vēl nav importēti.</Empty>
      )}
      {data?.available && (
        <>
          {items.length > 0 ? (
            <>
              <Stats
                items={[
                  {
                    label: "Atvērtas vakances",
                    value: number(data.open_count),
                  },
                  Boolean(span) && {
                    label: "Alga",
                    value: span.replace(" €/mēn.", ""),
                    unit: "€/mēn.",
                  },
                ]}
              />
              <List items={items} />
            </>
          ) : (
            <Empty>Nav atvērtu vakanču.</Empty>
          )}
          {brokered && brokered.count > 0 && (
            <Block title="Starpniecības sludinājumi">
              <List items={brokered.items} labelled={false} first={5} />
            </Block>
          )}
          {hasTrend(data.history) && (
            <Block title="Atvērtās vakances pa mēnešiem">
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
                    <CartesianGrid vertical={false} stroke="#ececf0" />
                    <XAxis
                      dataKey="label"
                      tickLine={false}
                      axisLine={false}
                      minTickGap={16}
                      tick={{ fontSize: 12, fill: "#626269" }}
                    />
                    <YAxis
                      width={32}
                      allowDecimals={false}
                      tickLine={false}
                      axisLine={false}
                      tick={{ fontSize: 12, fill: "#626269" }}
                    />
                    <Tooltip
                      isAnimationActive={false}
                      cursor={{ fill: "#f5f5f7" }}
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
            </Block>
          )}
          <AboutData>
            {hasTrend(data.history) && (
              <p>
                {csp
                  ? "Sludinājumi, kas bija redzami mēneša pēdējā novērošanas dienā (kopš 2025. gada augusta)."
                  : "Vakanču skaits pēdējā datu kopijā katrā mēnesī."}
              </p>
            )}
            {brokered && brokered.count > 0 && (
              <p>
                Starpniecības sludinājumi ir personāla atlases starpnieka
                sludinājumi, kuros darba devējs nav nosaukts. Tie nav ieskaitīti
                šī uzņēmuma vakanču skaitā.
              </p>
            )}
            {data.notes.map((note) => (
              <p key={note}>{note}</p>
            ))}
            {csp && (
              <p>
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
          </AboutData>
        </>
      )}
    </section>
  );
}
