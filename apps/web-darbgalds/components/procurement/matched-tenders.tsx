"use client";
import type { ReactNode } from "react";
import { number, plural } from "@shared/lib/format";
import { matchReason, type TenderMatches } from "@shared/lib/procurement";
import { useFetched } from "@design/company-tab-ui";
import TenderPreview from "../previews/tender-preview";
import { useMarkedRow } from "../workbench/marked-row";
import PaneHeader from "../workbench/pane-header";
import { PaneEmpty, PaneNote } from "../workbench/pane-parts";
import Workbench from "../workbench/workbench";
import TenderRow from "./tender-row";

/** Open tenders whose CPV codes match a company's own contracts and bids, best match first. */
export default function MatchedTenders({
  company,
  rail,
}: {
  company: string;
  rail: ReactNode;
}) {
  const { data, error, retry } = useFetched<TenderMatches>(
    `/api/v1/companies/${company}/tender-matches?limit=50`,
    "Atbilstošos konkursus neizdevās ielādēt.",
  );
  const items = (data?.available && data.items) || [];
  const { marked, rowProps } = useMarkedRow(items.length, company);
  const item = items[marked];
  return (
    <Workbench
      railLabel="Filtri"
      workLabel="Konkursi"
      rail={rail}
      preview
      side={
        item && <TenderPreview item={item} reason={matchReason(item.match)} />
      }
    >
      <PaneHeader
        title="Atbilstošie konkursi"
        meta={
          !data && !error
            ? "Meklē atbilstošos konkursus…"
            : data?.available
              ? `${number(data.total)} ${plural(data.total, "atvērts konkurss", "atvērti konkursi")}`
              : ""
        }
      />
      {items.length > 0 && data && (
        <PaneNote>
          Tajās CPV klasēs, kurās uzņēmums jau ir slēdzis līgumus vai iesniedzis
          piedāvājumus.
          {data.total > items.length &&
            ` Parādīti ${number(items.length)} labāk atbilstošie.`}
        </PaneNote>
      )}
      {error && (
        <PaneEmpty
          failed
          title="Konkursi nav pieejami"
          actions={
            <button type="button" className="button" onClick={retry}>
              Mēģināt vēlreiz
            </button>
          }
        >
          {error}
        </PaneEmpty>
      )}
      {data && !data.available && (
        <PaneEmpty title="Atvērto konkursu dati vēl nav importēti" />
      )}
      {data?.available && !items.length && (
        <PaneEmpty title="Atbilstošu konkursu nav">
          {data.profile.length
            ? "Šobrīd nav atvērtu konkursu tajās CPV klasēs, kurās uzņēmums ir piedalījies."
            : "Uzņēmumam nav IUB līgumu vai EIS piedāvājumu ar CPV kodu, pēc kā meklēt."}
        </PaneEmpty>
      )}
      <ul>
        {items.map((item, index) => (
          <TenderRow
            key={item.id}
            item={item}
            showDate
            reason={matchReason(item.match)}
            rowProps={rowProps(index)}
          />
        ))}
      </ul>
      {data?.note && (
        <details className="data-note">
          <summary>Kā atlasīts</summary>
          <p>{data.note}</p>
        </details>
      )}
    </Workbench>
  );
}
