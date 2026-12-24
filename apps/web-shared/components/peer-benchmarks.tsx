import type { IndustrySort } from "@shared/lib/industry-comparison";
import type {
  IndustryComparison,
  PeerBenchmarks as Benchmarks,
} from "@shared/lib/industry-comparison";
import { number } from "@shared/lib/format";
import { Stats } from "@design/company-tab-ui";

const metrics: { key: IndustrySort; label: string; unit: string }[] = [
  { key: "turnover", label: "Apgrozījums", unit: "EUR" },
  { key: "profit_after_tax", label: "Peļņa pēc nodokļa", unit: "EUR" },
  { key: "margin", label: "Peļņas marža", unit: "%" },
  { key: "employees", label: "Darbinieki", unit: "" },
];

const value = (key: IndustrySort, n: number | null) =>
  n == null ? "—" : number(n, key === "margin" ? 1 : 0);

const rankedBy: Record<IndustrySort, string> = {
  turnover: "apgrozījuma",
  profit_after_tax: "peļņas",
  margin: "peļņas maržas",
  employees: "darbinieku skaita",
};

/** This company's place and its figures, each with the peer median beneath. */
export function PeerSummary({
  result,
  data,
  sort,
}: {
  result: IndustryComparison;
  data?: Benchmarks;
  sort: IndustrySort;
}) {
  const rank = result.company.rank;
  return (
    <Stats
      items={[
        rank != null && {
          label: `Vieta pēc ${rankedBy[sort]}`,
          value: `${number(rank)}.`,
          unit: `no ${number(result.ranked_total)}`,
        },
        ...metrics.map(({ key, label, unit }) => {
          const own = data?.metrics[key].selected_value ?? result.company[key];
          const median = data?.metrics[key].median;
          return {
            label,
            value: value(key, own),
            unit: own == null ? undefined : unit,
            hint: median != null && `mediāna ${value(key, median)} ${unit}`,
          };
        }),
      ]}
    />
  );
}

/** Cohort size, middle range and percentile per metric, for "Par datiem". */
export function PeerNotes({ data }: { data: Benchmarks }) {
  if (data.population_count === 0) return null;
  return (
    <>
      <p>
        Etalons izmanto visus pārējos atlasītos uzņēmumus, ne tikai ielādētās
        rindas; šo uzņēmumu aprēķinā neiekļauj.
      </p>
      <ul>
        {metrics.map(({ key, label, unit }) => {
          const metric = data.metrics[key];
          const u = unit ? ` ${unit}` : "";
          return (
            <li key={key}>
              {label}: mediāna {value(key, metric.median)}
              {u}
              {metric.count >= 4 &&
                `; vidējie 50% ${value(key, metric.q1)}–${value(key, metric.q3)}${u}`}
              {`; ${number(metric.count)} ${metric.count === 1 ? "uzņēmums" : "uzņēmumi"} ar zināmu rādītāju, ${number(metric.missing_count)} bez`}
              {metric.selected_percentile != null &&
                `; šī uzņēmuma ${number(metric.selected_percentile, 1)}. procentile`}
            </li>
          );
        })}
      </ul>
    </>
  );
}
