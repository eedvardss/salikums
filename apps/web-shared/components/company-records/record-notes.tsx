import styles from "@design/company-records.module.css";
import { number, plural } from "../../lib/format";
import {
  factSourceCaption,
  type CompanyRecords,
} from "../../lib/register-facts";

/** What an entry in these lists means. */
export const recordsIntro =
  "VID, PTAC, Iepirkumu uzraudzības biroja un Uzņēmumu reģistra atvērto datu ieraksti ar šī uzņēmuma reģistrācijas numuru. Ieraksts nozīmē tikai to, ka iestāde to publicējusi.";

/** The API's notes and every list that was checked. */
export function RecordNotes({ notes, sources }: CompanyRecords) {
  return (
    <>
      {notes.map((note) => (
        <p key={note}>{note}</p>
      ))}
      <ul className={styles.sources}>
        {sources.map((source) => (
          <li key={source.key}>
            <a href={source.dataset_url} target="_blank" rel="noreferrer">
              {source.title}
            </a>{" "}
            · {source.publisher} · {source.licence_id} ·{" "}
            {number(source.row_count)}{" "}
            {plural(source.row_count, "ieraksts", "ieraksti")} ·{" "}
            {factSourceCaption(source)}
          </li>
        ))}
      </ul>
    </>
  );
}
