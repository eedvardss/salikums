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
import { date, number } from "@shared/lib/format";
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
} from "@shared/lib/vacancies";
import { chartAxis, chartGrid, ChartPlot, ChartTooltip } from "./chart";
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
} from "@design/company-tab-ui";

const failure = "Vakances neizdevās ielādēt.";

function VacancyRow({
  item,
  labelled = true,
}: {
  item: Vacancy;
  labelled?: boolean;
}) {
  const salary = vacancySalary(item);
  const terms = vacancyTerms(item);
  const title = vacancyTitle(item.title);
  const method = labelled ? linkLabel(item) : "";
  return (
    <li className={tab.row}>
      <div className={tab.main}>
        <p className={tab.name}>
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
          {method && <span className={tab.muted}> · {method}</span>}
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

function VacancyList({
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
          <VacancyRow key={item.id} item={item} labelled={labelled} />
        ))}
      </ul>
      <More left={items.length - count} onClick={more} />
    </>
  );
}

/** Open vacancies at each month's last import. */
function VacancyTrend({ history }: { history: Result["history"] }) {
  const chart = history.map((point) => ({
    ...point,
    label: monthLabel(point.month),
  }));
  return (
    <Block title="Atvērtās vakances pa mēnešiem">
      <ChartPlot
        short
        label={`Atvērto vakanču skaits pa mēnešiem: ${chart
          .map((point) => `${point.label} ${point.open_vacancies}`)
          .join(", ")}`}
      >
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={chart}
            margin={{ top: 6, right: 8, bottom: 0, left: 0 }}
          >
            <CartesianGrid {...chartGrid} />
            <XAxis dataKey="label" minTickGap={16} {...chartAxis} />
            <YAxis width={32} allowDecimals={false} {...chartAxis} />
            <Tooltip
              isAnimationActive={false}
              cursor={{ fill: "var(--soft)" }}
              content={({ active, payload }) =>
                active && payload?.[0] ? (
                  <ChartTooltip
                    title={payload[0].payload.label}
                    value={`${number(Number(payload[0].value))} atvērtas vakances`}
                  />
                ) : null
              }
            />
            <Bar
              dataKey="open_vacancies"
              fill="var(--chart-1)"
              maxBarSize={28}
              isAnimationActive={false}
            />
          </BarChart>
        </ResponsiveContainer>
      </ChartPlot>
    </Block>
  );
}

function VacancySources({ data }: { data: Result }) {
  const brokered = data.intermediated;
  const csp = data.sources.find((source) => source.key === "csp:vacancies");
  return (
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
          Starpniecības sludinājumi ir personāla atlases starpnieka sludinājumi,
          kuros darba devējs nav nosaukts. Tie nav ieskaitīti šī uzņēmuma
          vakanču skaitā.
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
              csp.licence_url || "https://creativecommons.org/licenses/by/4.0/"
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
  return (
    <section aria-labelledby="vacancies-title" aria-busy={!data && !error}>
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
              <VacancyList items={items} />
            </>
          ) : (
            <Empty>Nav atvērtu vakanču.</Empty>
          )}
          {brokered && brokered.count > 0 && (
            <Block title="Starpniecības sludinājumi">
              <VacancyList items={brokered.items} labelled={false} first={5} />
            </Block>
          )}
          {hasTrend(data.history) && <VacancyTrend history={data.history} />}
          <VacancySources data={data} />
        </>
      )}
    </section>
  );
}
