"use client";

import { ArrowUpRight } from "lucide-react";
import { date, number } from "../lib/format";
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
} from "../lib/vacancies";
import { OpenVacanciesChart } from "@design/open-vacancies-chart";
import {
  AboutData,
  Block,
  Empty,
  More,
  Stats,
  Status,
  TabTitle,
  tab,
} from "./company-tab-ui";
import { useFetched } from "./use-fetched";
import { useReveal } from "./use-reveal";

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
          {method && <span className={tab.quiet}> · {method}</span>}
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
  const months = history.map((point) => ({
    ...point,
    label: monthLabel(point.month),
  }));
  return (
    <Block title="Atvērtās vakances pa mēnešiem">
      <OpenVacanciesChart
        months={months}
        label={`Atvērto vakanču skaits pa mēnešiem: ${months
          .map((month) => `${month.label} ${month.open_vacancies}`)
          .join(", ")}`}
      />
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
