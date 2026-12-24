"use client";

import { number, plural } from "@shared/lib/format";
import { matchReason } from "@shared/lib/procurement";
import { useTenderMatches } from "@shared/components/procurement/use-tender-matches";
import { sectionStyles as s } from "./section-ui";
import TenderRow from "./tender-row";

/** Open tenders whose CPV codes match a company's own contracts and bids, best match first. */
export default function MatchedTenders({ company }: { company: string }) {
  const { data, error, retry, emptyText } = useTenderMatches(company);
  return (
    <>
      <p className={s.summary}>
        {!data && !error ? (
          "Meklē atbilstošos konkursus…"
        ) : data?.available ? (
          <>
            {number(data.total)}{" "}
            {plural(data.total, "atvērts konkurss", "atvērti konkursi")}{" "}
            <span>
              tajās CPV klasēs, kurās uzņēmums jau ir slēdzis līgumus vai
              iesniedzis piedāvājumus.
            </span>
          </>
        ) : (
          ""
        )}
      </p>
      <p className={s.status} role="status">
        {data && data.total > data.items.length
          ? `Parādīti ${number(data.items.length)} labāk atbilstošie.`
          : ""}
        {error && (
          <>
            {error}
            <button type="button" onClick={retry}>
              Mēģināt vēlreiz
            </button>
          </>
        )}
      </p>
      {data && !data.available && (
        <p className={s.empty}>Atvērto konkursu dati vēl nav importēti.</p>
      )}
      {data?.available &&
        (data.items.length ? (
          <ul className={s.ledger} style={{ marginTop: 12 }}>
            {data.items.map((item) => (
              <TenderRow
                key={item.id}
                item={item}
                showDate
                reason={matchReason(item.match)}
              />
            ))}
          </ul>
        ) : (
          <p className={s.empty}>{emptyText}</p>
        ))}
      {data?.note && (
        <details className={s.sources}>
          <summary>Kā atlasīts</summary>
          <p>{data.note}</p>
        </details>
      )}
    </>
  );
}
