import type { CSSProperties } from "react";
import { ChevronDown } from "lucide-react";
import { statementName } from "@shared/lib/financial";
import { date, number } from "@shared/lib/format";
import {
  coverageText,
  explain,
  formatValue,
  missingSummary,
  positionText,
  reasonText,
  stripLayout,
  type IndustryRatios,
  type RatioMetric,
} from "@shared/lib/industry-ratios";
import styles from "@design/industry-ratios.module.css";
import {
  CalcChips,
  CalcFoot,
  CalcInputs,
  CalcPanel,
  CalcResult,
  calc,
} from "../calc-panel";

const sourceUrl = "https://data.gov.lv/dati/dataset/gada-parskatu-finansu-dati";

/** One ratio: this company's value and place among its peers, opening to the calculation. */
export function RatioRow({
  metric,
  data,
}: {
  metric: RatioMetric;
  data: IndustryRatios;
}) {
  const how = explain(metric.key, data);
  const own = metric.selected_value;
  const position = positionText(metric);
  return (
    <details className={styles.item}>
      <summary>
        <span className={styles.label}>{how.label}</span>
        <span className={styles.value} data-missing={own == null || undefined}>
          {own != null ? formatValue(own, metric.unit) : "nav datu"}
        </span>
        <DistributionStrip metric={metric} />
        <span className={styles.position}>
          {own == null
            ? metric.selected_reason &&
              reasonText(metric.selected_reason, data.year)
            : (position ??
              (metric.count
                ? `par maz salīdzināmo (${number(metric.count)})`
                : "nav salīdzināmo"))}
          <small>
            {metric.median != null && (
              <>mediāna {formatValue(metric.median, metric.unit)} · </>
            )}
            {coverageText(metric)}
          </small>
        </span>
        <span className={styles.how}>
          Kā aprēķināts
          <ChevronDown size={13} aria-hidden="true" />
        </span>
      </summary>
      <CalcPanel>
        <CalcResult
          formula={how.formula}
          result={
            how.result && how.inputs.length > 1
              ? how.result
              : !how.result && metric.selected_reason
                ? `Šim uzņēmumam nav aprēķināms: ${reasonText(metric.selected_reason, data.year)}.`
                : undefined
          }
        />
        {data.company.report_id && (
          <CalcInputs
            caption="Šī uzņēmuma aprēķina dati"
            inputs={how.inputs.map((input) => ({
              key: input.key,
              label: input.label,
              origin: statementName(input.field),
              period: input.period,
              value: input.value,
            }))}
          />
        )}
        <PeerDistribution metric={metric} data={data} />
        <RatioSources metric={metric} data={data} notes={how.notes} />
      </CalcPanel>
    </details>
  );
}

/** The peers' percentiles, or only the median while there are too few of them. */
function PeerDistribution({
  metric,
  data,
}: {
  metric: RatioMetric;
  data: IndustryRatios;
}) {
  if (metric.count === 0)
    return <p>Salīdzināmajiem uzņēmumiem vērtība nav aprēķināma.</p>;
  if (metric.count < data.min_distribution_count)
    return (
      <p>
        Nozares mediāna {formatValue(metric.median, metric.unit)} (
        {number(metric.count)} uzņēmumi). Sadalījumu rāda no{" "}
        {data.min_distribution_count} uzņēmumiem.
      </p>
    );
  const quantiles: [string, number | null][] = [
    ["P10", metric.p10],
    ["P25", metric.q1],
    ["mediāna", metric.median],
    ["P75", metric.q3],
    ["P90", metric.p90],
  ];

  return (
    <CalcChips
      label={`Nozarē · ${number(metric.count)} uzņēmumi`}
      chips={quantiles.map(([label, value]) => [
        label,
        formatValue(value, metric.unit),
      ])}
    />
  );
}

/** Why values are missing, method notes and the reports used. */
function RatioSources({
  metric,
  data,
  notes,
}: {
  metric: RatioMetric;
  data: IndustryRatios;
  notes: string[];
}) {
  const missing = missingSummary(metric, data.year);
  // These ratios compare two years, so the earlier report is a source as well.
  const usesPreviousYear =
    metric.group === "earnings_quality" && metric.key !== "cash_conversion";

  return (
    <CalcFoot>
      {missing.length > 0 && (
        <>
          <p>
            Vērtība zināma {number(metric.count)} no{" "}
            {number(metric.count + metric.missing_count)} uzņēmumiem; bez
            vērtības:
          </p>
          <ul className={calc.sources}>
            {missing.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </>
      )}
      {notes.map((note) => (
        <p key={note}>{note}</p>
      ))}
      <p>
        <a href={sourceUrl} target="_blank" rel="noreferrer">
          UR gada pārskati
        </a>
        {data.company.report_id && (
          <>
            {" "}
            · pārskats {data.company.report_id} ({data.year})
            {usesPreviousYear && data.company.previous_report_id && (
              <>
                {" "}
                un {data.company.previous_report_id} ({data.previous_year})
              </>
            )}
          </>
        )}{" "}
        · dati {date(data.snapshot_at)}
      </p>
    </CalcFoot>
  );
}

/** Shared distribution strip: 10th–90th percentile line, quartile box, median, company. */
function DistributionStrip({ metric }: { metric: RatioMetric }) {
  const strip = stripLayout(metric);
  if (!strip) return <span className={styles.fewPeers}>maza izlase</span>;
  const span = (from: number, to: number) =>
    ({ left: `${from}%`, width: `${Math.max(to - from, 0.5)}%` }) as const;
  return (
    <span className={styles.strip} aria-hidden="true">
      {strip.zero != null && (
        <span className={styles.zero} style={{ left: `${strip.zero}%` }} />
      )}
      <span className={styles.whisker} style={span(...strip.whisker)} />
      <span className={styles.box} style={span(...strip.box)} />
      <span className={styles.median} style={{ left: `${strip.median}%` }} />
      {strip.marker != null && (
        <span
          className={styles.marker}
          data-overflow={strip.overflow ?? undefined}
          style={{ "--at": `${strip.marker}%` } as CSSProperties}
        />
      )}
    </span>
  );
}
