import type { IndustrySort } from "@/lib/industry-comparison";
import type { PeerBenchmarks as Benchmarks } from "@/lib/industry-comparison";
import { number } from "@/lib/format";
import styles from "./peer-benchmarks.module.css";

const metrics: { key: IndustrySort; label: string; unit: string }[] = [
  { key: "turnover", label: "Apgrozījums", unit: " EUR" },
  { key: "profit_after_tax", label: "Peļņa pēc nodokļa", unit: " EUR" },
  { key: "margin", label: "Peļņas marža", unit: "%" },
  { key: "employees", label: "Darbinieki", unit: "" },
];

export default function PeerBenchmarks({
  data,
  onShowRatios,
}: {
  data: Benchmarks;
  onShowRatios?: () => void;
}) {
  // The comparison table already gives the source-specific empty-state text.
  if (data.population_count === 0) return null;
  return (
    <div
      className={styles.benchmarks}
      aria-label="Salīdzināmo uzņēmumu etalons"
    >
      <p className={styles.caption}>
        Salīdzināmo uzņēmumu etalons · bez šī uzņēmuma
        {onShowRatios && (
          <>
            {" · "}
            <button
              type="button"
              className={styles.more}
              onClick={onShowRatios}
            >
              Likviditāte, kapitāls un peļņas kvalitāte →
            </button>
          </>
        )}
      </p>
      <dl className={styles.metrics}>
        {metrics.map(({ key, label, unit }) => {
          const metric = data.metrics[key];
          const value = (n: number | null) =>
            n == null ? "—" : `${number(n, key === "margin" ? 1 : 0)}${unit}`;
          return (
            <div key={key}>
              <dt>{label}</dt>
              <dd>
                <span className={styles.median}>
                  {value(metric.median)}
                  <small> mediāna</small>
                </span>
                {metric.count >= 4 && (
                  <span className={styles.range}>
                    Vidējie 50%: {value(metric.q1)}–{value(metric.q3)}
                  </span>
                )}
                <span className={styles.context}>
                  <span
                    title={`${number(metric.count)} citi uzņēmumi ar zināmu rādītāju; ${number(metric.missing_count)} bez šī rādītāja. Trūkstošās vērtības neiekļauj aprēķinā.`}
                  >
                    {number(metric.count)}{" "}
                    {metric.count === 1 ? "uzņēmums" : "uzņēmumi"}
                  </span>
                  {metric.selected_percentile != null && (
                    <span
                      title="Šī uzņēmuma procentile: uzņēmumu daļa ar zemāku vērtību un puse uzņēmumu ar vienādu vērtību. Augstāka procentile nenozīmē labāku uzņēmumu."
                      aria-label={`Šis uzņēmums: ${number(metric.selected_percentile, 1)}. procentile`}
                    >
                      {number(metric.selected_percentile, 1)}. procentile
                    </span>
                  )}
                </span>
              </dd>
            </div>
          );
        })}
      </dl>
    </div>
  );
}
