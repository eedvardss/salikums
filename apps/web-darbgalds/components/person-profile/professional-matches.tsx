"use client";
import Link from "next/link";
import ScrollResults from "../scroll-results";
import { useMoreRows } from "@shared/components/use-more-rows";
import { PaneNote } from "../workbench/pane-parts";
import { RecordList, RecordRow } from "../workbench/record-list";
import {
  professionalKinds,
  type ProfessionalMatch,
  type DataPage,
} from "@shared/lib/professional";

/** Licence records of someone with the same name in the same company. */
export default function ProfessionalMatches({
  reference,
  initial,
}: {
  reference: string;
  initial: DataPage<ProfessionalMatch>;
}) {
  const matches = useMoreRows({
    initial,
    url: (offset) =>
      `/api/v1/people/${encodeURIComponent(reference)}/professional-matches?offset=${offset}`,
    pageOf: (page: DataPage<ProfessionalMatch>) => page,
    itemKey: (item) => item.reference,
    errorMessage: "Neizdevās ielādēt ierakstus.",
  });
  return (
    <>
      <PaneNote>
        Sakritība pēc vārda un uzņēmuma; personas identitāte nav apstiprināta.
      </PaneNote>
      <ScrollResults
        flow
        label="Saistītie profesionālie ieraksti"
        hasMore={matches.hasMore}
        loading={matches.loading}
        error={matches.error}
        onLoadMore={matches.loadMore}
        resetKey={reference}
      >
        <RecordList>
          {matches.items.map((item, index) => (
            <RecordRow
              key={item.reference}
              title={professionalKinds[item.kind]}
              href={`/professional/${encodeURIComponent(item.reference)}`}
              aside={item.source_id}
              rowProps={{ "data-row": index }}
            >
              {item.companies.map((company) => company.name).join(" · ")}
              {item.shared_company_count > item.companies.length
                ? ` · +${item.shared_company_count - item.companies.length}`
                : ""}
            </RecordRow>
          ))}
        </RecordList>
      </ScrollResults>
      {matches.capped && (
        <PaneNote>
          Precizē meklējumu <Link href="/people">personu meklēšanā</Link>.
        </PaneNote>
      )}
    </>
  );
}
