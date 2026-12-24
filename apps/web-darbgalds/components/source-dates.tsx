import type { Profile } from "@shared/lib/types";
import { date } from "@shared/lib/format";
import {
  copyDateNote,
  copyDates,
  readingNotes,
} from "@shared/lib/source-notes";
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
        Datu kopija {date(snapshot)} {copyDateNote}
      </p>
      <ul className={styles.sources}>
        {groupedSources(sources).map((source, index) => {
          const url = safeUrl(source.url);
          return (
            <li key={`${source.name}:${index}`}>
              {url ? (
                <a href={url} target="_blank" rel="noreferrer">
                  {source.name}
                </a>
              ) : (
                source.name
              )}
              <span>{copyDates(source)}</span>
            </li>
          );
        })}
      </ul>
      {readingNotes.map((note) => (
        <p key={note}>{note}</p>
      ))}
    </>
  );
}
