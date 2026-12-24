import type { Profile } from "@shared/lib/types";
import { date } from "@shared/lib/format";
import { groupedSources, safeUrl } from "@shared/lib/supplemental";
import styles from "./source-dates.module.css";

/** Each source with the dates its records were copied, and how to read the figures. */
export default function SourceDates({
  sources,
  snapshot,
}: {
  sources: Profile["sources"];
  snapshot: string;
}) {
  return (
    <>
      <p>
        Datu kopija {date(snapshot)} Kopijas datums nenorāda, kad mainījies
        katrs ieraksts. Aktuālo informāciju pārbaudi pirmavotā.
      </p>
      <ul className={styles.sources}>
        {groupedSources(sources).map((source, index) => {
          const url = safeUrl(source.url);
          const first = date(source.first);
          const last = date(source.last);
          return (
            <li key={`${source.name}:${index}`}>
              {url ? (
                <a href={url} target="_blank" rel="noreferrer">
                  {source.name}
                </a>
              ) : (
                source.name
              )}
              <span>{first === last ? first : `${first} – ${last}`}</span>
            </li>
          );
        })}
      </ul>
      <p>
        — nozīmē, ka avotā nav datu; 0 ir publicēta nulle. Individuālie un
        konsolidētie pārskati netiek summēti. LVL pārskati netiek pārrēķināti
        EUR.
      </p>
      <p>
        VID darbinieku vidējais skaits un UR gada pārskata darbinieki ir
        atšķirīgi rādītāji. Saistība ar uzņēmumu pati par sevi nenorāda uz
        risku; ieraksta neesamība nav apliecinājums riska neesamībai.
      </p>
    </>
  );
}
