"use client";
import { useEffect, useState } from "react";
import { date, number } from "@shared/lib/format";
import {
  GROUPS,
  cohortDescription,
  type IndustryRatios as Ratios,
} from "@shared/lib/industry-ratios";
import { AboutData } from "@shared/components/company-tab-ui";
import styles from "@design/industry-ratios.module.css";
import { RatioRow } from "@shared/components/industry-ratios/ratio-row";

/** The peers' ratios for one selection; data of another selection is never returned. */
function useIndustryRatios(
  id: string,
  year: number,
  scope: string,
  similar: boolean,
) {
  const key = JSON.stringify([id, year, scope, similar]);
  const [state, setState] = useState<{ key: string; data: Ratios } | null>(
    null,
  );
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const data = state?.key === key ? state.data : null;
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
  }, [id, year, scope, similar, key, attempt]);

  return { data, error, retry: () => setAttempt((n) => n + 1) };
}

/** Why there is nothing to compare with, or null when there is. */
function noPeersReason(data: Ratios) {
  if (data.reason === "missing_industry")
    return "Nav nozares koda, tāpēc salīdzināmo uzņēmumu kopu nevar noteikt.";
  if (data.reason === "missing_size_reference")
    return `“Līdzīgs apgrozījums” prasa šī uzņēmuma pozitīvu ${data.year}. gada apgrozījumu.`;
  if (data.reason === "cohort_too_large")
    return "Salīdzināmo uzņēmumu kopa ir pārāk liela. Izvēlies šaurāku nozari.";
  if (data.population_count === 0)
    return "Šajā nozarē un gadā nav citu uzņēmumu ar salīdzināmiem pārskatiem.";
  return null;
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
  const { data, error, retry } = useIndustryRatios(id, year, scope, similar);
  const busy = !data && !error;
  const emptyReason = data && noPeersReason(data);
  return (
    <div className={styles.ratios} aria-busy={busy}>
      <p className="sr-only" role="status">
        {busy ? "Ielādē nozares rādītājus…" : ""}
      </p>
      {error ? (
        <p className={styles.message}>
          {error}{" "}
          <button type="button" className="text-action" onClick={retry}>
            Mēģināt vēlreiz
          </button>
        </p>
      ) : !data ? (
        <div className={styles.loading} aria-hidden="true" />
      ) : emptyReason ? (
        <p className={styles.message}>{emptyReason}</p>
      ) : (
        <PeerRatios data={data} />
      )}
    </div>
  );
}

function PeerRatios({ data }: { data: Ratios }) {
  return (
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
      <StripLegend />
      {GROUPS.map((group) => (
        <RatioGroup key={group.key} group={group} data={data} />
      ))}
      <RatioMethod data={data} />
    </>
  );
}

function RatioGroup({
  group,
  data,
}: {
  group: (typeof GROUPS)[number];
  data: Ratios;
}) {
  const metrics = data.metrics.filter((m) => m.group === group.key);
  if (!metrics.length) return null;
  const heading = `ratio-group-${group.key}`;
  return (
    <section className={styles.group} aria-labelledby={heading}>
      <h3 id={heading}>
        {group.label}
        {group.key === "earnings_quality" && (
          <span>
            {data.previous_year} → {data.year}; naudas plūsma {data.year}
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
}

function StripLegend() {
  return (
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
  );
}

function RatioMethod({ data }: { data: Ratios }) {
  return (
    <AboutData>
      <p>
        Salīdzināmie uzņēmumi ir tā pati atlase kā sarakstā: aktīvi uzņēmumi ar
        to pašu NACE kodu (vai divīziju), kuriem ir izvēlētā gada individuālais
        EUR pārskats par pilnu kalendāro gadu; konsolidētos pārskatus un
        nepilnus periodus neiekļauj. Šī uzņēmuma vērtību aprēķina pēc tā paša
        pārskata noteikuma un tās pašas formulas; sadalījumā to neiekļauj.
      </p>
      <p>
        Katram rādītājam atsevišķi norādīts, cik uzņēmumiem vērtība ir zināma un
        kāpēc pārējiem tās nav; trūkstošas vērtības neuzskata par nulli.
        Procentiles aprēķina ar lineāru interpolāciju pozīcijā (n−1) × p. Šī
        uzņēmuma procentile P = 100 × (zemākas vērtības + puse vienādo vērtību)
        / uzņēmumu skaits ar zināmu vērtību; to un sadalījumu rāda, ja vērtība
        zināma vismaz {data.min_distribution_count} citiem uzņēmumiem.
        Ceturtdaļa izriet no procentiles. Augstāka procentile nenozīmē labāku
        uzņēmumu.
      </p>
      <p>
        Josla katram rādītājam aptver salīdzināmo uzņēmumu 10.–90. procentili;
        ja šī uzņēmuma vērtība ir ārpus tās, atzīme ir joslas malā. Joslas
        mērogs nav lineārs: tālāk no mediānas attālumi ir saspiesti, lai garās
        astes neaizēnotu vidējos 50%. Tā rāda secību un aptuvenu vietu; precīzās
        vērtības ir sadaļā “Kā aprēķināts”. Izmaiņu rādītāji salīdzina{" "}
        {data.previous_year}. un {data.year}. gada individuālos pārskatus par
        pilnu kalendāro gadu. Nozares kods nāk no jaunākajiem VID datiem un var
        neatspoguļot vēsturisko gadu. Datu kopija: {date(data.snapshot_at)}
      </p>
    </AboutData>
  );
}
