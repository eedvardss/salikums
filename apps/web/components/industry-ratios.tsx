"use client";
import { useEffect, useState, type CSSProperties } from "react";
import { ChevronDown } from "lucide-react";
import { statementName } from "@/lib/financial";
import { date, number } from "@/lib/format";
import {
  GROUPS,
  cohortDescription,
  coverageText,
  explain,
  formatValue,
  missingSummary,
  positionText,
  reasonText,
  stripLayout,
  type IndustryRatios as Ratios,
  type RatioMetric,
} from "@/lib/industry-ratios";
import styles from "./industry-ratios.module.css";

const sourceUrl = "https://data.gov.lv/dati/dataset/gada-parskatu-finansu-dati";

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

function RatioRow({ metric, data }: { metric: RatioMetric; data: Ratios }) {
  const how = explain(metric.key, data);
  const own = metric.selected_value;
  const position = positionText(metric);
  const enough = metric.count >= data.min_distribution_count;
  const missing = missingSummary(metric, data.year);
  const quantiles: [string, number | null][] = [
    ["10. procentile", metric.p10],
    ["25. procentile", metric.q1],
    ["Mediāna", metric.median],
    ["75. procentile", metric.q3],
    ["90. procentile", metric.p90],
  ];
  const yearly =
    metric.group === "earnings_quality" && metric.key !== "cash_conversion";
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
      <div className={styles.panel}>
        <p className={styles.formula}>{how.formula}</p>
        {how.result ? (
          <p className={styles.formula}>{how.result}</p>
        ) : (
          metric.selected_reason && (
            <p className={styles.formula}>
              Šim uzņēmumam nav aprēķināms:{" "}
              {reasonText(metric.selected_reason, data.year)}.
            </p>
          )
        )}
        {data.company.report_id && (
          <table className={styles.inputs}>
            <caption className="sr-only">Šī uzņēmuma aprēķina dati</caption>
            <thead>
              <tr>
                <th scope="col">Posteņis</th>
                <th scope="col">Datums vai periods</th>
                <th scope="col">Vērtība</th>
              </tr>
            </thead>
            <tbody>
              {how.inputs.map((input) => (
                <tr key={input.key}>
                  <th scope="row">
                    {input.label}
                    <small>{statementName(input.field)}</small>
                  </th>
                  <td>{input.period}</td>
                  <td>{input.value}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <p>
          <strong>Salīdzināmie uzņēmumi:</strong>{" "}
          {metric.count === 0
            ? "nevienam nav aprēķināma vērtība."
            : enough
              ? quantiles
                  .map(
                    ([label, value]) =>
                      `${label} ${formatValue(value, metric.unit)}`,
                  )
                  .join(" · ")
              : `mediāna ${formatValue(metric.median, metric.unit)}. Sadalījumu un procentili rāda, ja vērtība zināma vismaz ${data.min_distribution_count} uzņēmumiem.`}
        </p>
        <p>
          Vērtība zināma {number(metric.count)} no{" "}
          {number(metric.count + metric.missing_count)} citiem uzņēmumiem
          {missing.length ? "; bez vērtības:" : "."}
        </p>
        {missing.length > 0 && (
          <ul className={styles.missing}>
            {missing.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        )}
        {how.notes.map((note) => (
          <p className={styles.note} key={note}>
            {note}
          </p>
        ))}
        <p className={styles.note}>
          Avots:{" "}
          <a href={sourceUrl} target="_blank" rel="noreferrer">
            UR gada pārskati
          </a>
          {data.company.report_id && (
            <>
              , pārskats {data.company.report_id} ({data.year})
              {yearly && data.company.previous_report_id && (
                <>
                  {" "}
                  un {data.company.previous_report_id} ({data.previous_year})
                </>
              )}
            </>
          )}
          . Datu kopija: {date(data.snapshot_at)}
        </p>
      </div>
    </details>
  );
}

/** Industry distributions for liquidity, capital and earnings-quality ratios. */
export default function IndustryRatios({
  id,
  year,
  scope,
  similar,
}: {
  id: string;
  year: number;
  scope: string;
  similar: boolean;
}) {
  const key = JSON.stringify([id, year, scope, similar]);
  const [state, setState] = useState<{ key: string; data: Ratios } | null>(
    null,
  );
  const [error, setError] = useState(""),
    [retry, setRetry] = useState(0);
  const data = state?.key === key ? state.data : null;
  const busy = !data && !error;
  useEffect(() => {
    const abort = new AbortController();
    setError("");
    const params = new URLSearchParams({
      year: String(year),
      scope,
      similar: similar ? "1" : "0",
    });
    fetch(`/api/v1/companies/${id}/industry-ratios?${params}`, {
      signal: abort.signal,
    })
      .then((r) => {
        if (!r.ok) throw Error(String(r.status));
        return r.json() as Promise<Ratios>;
      })
      .then((result) => {
        if (!abort.signal.aborted) setState({ key, data: result });
      })
      .catch(() => {
        if (!abort.signal.aborted)
          setError("Nozares rādītājus neizdevās ielādēt.");
      });
    return () => abort.abort();
  }, [id, year, scope, similar, key, retry]);

  return (
    <div className={styles.ratios} aria-busy={busy}>
      <p className="sr-only" role="status">
        {busy ? "Ielādē nozares rādītājus…" : ""}
      </p>
      {error ? (
        <p className={styles.message}>
          {error}{" "}
          <button
            type="button"
            className="text-action"
            onClick={() => setRetry((n) => n + 1)}
          >
            Mēģināt vēlreiz
          </button>
        </p>
      ) : !data ? (
        <div className={styles.loading} aria-hidden="true" />
      ) : data.reason === "missing_industry" ? (
        <p className={styles.message}>
          Nav nozares koda, tāpēc salīdzināmo uzņēmumu kopu nevar noteikt.
        </p>
      ) : data.reason === "missing_size_reference" ? (
        <p className={styles.message}>
          “Līdzīgs apgrozījums” prasa šī uzņēmuma pozitīvu {data.year}. gada
          apgrozījumu.
        </p>
      ) : data.reason === "cohort_too_large" ? (
        <p className={styles.message}>
          Salīdzināmo uzņēmumu kopa ir pārāk liela. Izvēlies šaurāku nozari.
        </p>
      ) : data.population_count === 0 ? (
        <p className={styles.message}>
          Šajā nozarē un gadā nav citu uzņēmumu ar salīdzināmiem pārskatiem.
        </p>
      ) : (
        <>
          <p className={styles.cohort}>
            {cohortDescription(data)} ·{" "}
            <strong>
              {number(data.population_count)}{" "}
              {data.population_count === 1 ? "cits uzņēmums" : "citi uzņēmumi"}
            </strong>
            , bez šī uzņēmuma
          </p>
          {!data.company.report_id && (
            <p className={styles.message}>
              Šim uzņēmumam nav salīdzināma {data.year}. gada individuālā EUR
              pārskata par pilnu kalendāro gadu; rāda tikai salīdzināmo uzņēmumu
              sadalījumu.
            </p>
          )}
          <ul className={styles.legend} aria-label="Apzīmējumi">
            <li>
              <span className={styles.legendWhisker} aria-hidden="true" />
              10.–90. procentile
            </li>
            <li>
              <span className={styles.legendBox} aria-hidden="true" />
              vidējie 50%
            </li>
            <li>
              <span className={styles.legendMedian} aria-hidden="true" />
              mediāna
            </li>
            <li>
              <span className={styles.legendMarker} aria-hidden="true" />
              šis uzņēmums
            </li>
          </ul>
          {GROUPS.map((group) => {
            const metrics = data.metrics.filter((m) => m.group === group.key);
            if (!metrics.length) return null;
            const heading = `ratio-group-${group.key}`;
            return (
              <section
                key={group.key}
                className={styles.group}
                aria-labelledby={heading}
              >
                <h3 id={heading}>
                  {group.label}
                  {group.key === "earnings_quality" && (
                    <span>
                      {data.previous_year} → {data.year}; naudas plūsma{" "}
                      {data.year}
                    </span>
                  )}
                </h3>
                <ul className={styles.list}>
                  {metrics.map((metric) => (
                    <li key={metric.key}>
                      <RatioRow metric={metric} data={data} />
                    </li>
                  ))}
                </ul>
              </section>
            );
          })}
          <details className="registry-source">
            <summary>Metode</summary>
            <p>
              Salīdzināmie uzņēmumi ir tā pati atlase kā sarakstā: aktīvi
              uzņēmumi ar to pašu NACE kodu (vai divīziju), kuriem ir izvēlētā
              gada individuālais EUR pārskats par pilnu kalendāro gadu;
              konsolidētos pārskatus un nepilnus periodus neiekļauj. Šī uzņēmuma
              vērtību aprēķina pēc tā paša pārskata noteikuma un tās pašas
              formulas; sadalījumā to neiekļauj.
            </p>
            <p>
              Katram rādītājam atsevišķi norādīts, cik uzņēmumiem vērtība ir
              zināma un kāpēc pārējiem tās nav; trūkstošas vērtības neuzskata
              par nulli. Procentiles aprēķina ar lineāru interpolāciju pozīcijā
              (n−1) × p. Šī uzņēmuma procentile P = 100 × (zemākas vērtības +
              puse vienādo vērtību) / uzņēmumu skaits ar zināmu vērtību; to un
              sadalījumu rāda, ja vērtība zināma vismaz{" "}
              {data.min_distribution_count} citiem uzņēmumiem. Ceturtdaļa izriet
              no procentiles. Augstāka procentile nenozīmē labāku uzņēmumu.
            </p>
            <p>
              Josla katram rādītājam aptver salīdzināmo uzņēmumu 10.–90.
              procentili; ja šī uzņēmuma vērtība ir ārpus tās, atzīme ir joslas
              malā. Joslas mērogs nav lineārs: tālāk no mediānas attālumi ir
              saspiesti, lai garās astes neaizēnotu vidējos 50%. Tā rāda secību
              un aptuvenu vietu; precīzās vērtības ir sadaļā “Kā aprēķināts”.
              Izmaiņu rādītāji salīdzina {data.previous_year}. un {data.year}.
              gada individuālos pārskatus par pilnu kalendāro gadu. Nozares kods
              nāk no jaunākajiem VID datiem un var neatspoguļot vēsturisko gadu.
              Datu kopija: {date(data.snapshot_at)}
            </p>
          </details>
        </>
      )}
    </div>
  );
}
