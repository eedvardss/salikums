"use client";
import Link from "next/link";
import ScrollResults from "@shared/components/scroll-results";
import { useProfessionalMatches } from "@shared/components/person-profile/use-person-records";
import { companyNames, professionalMatchText } from "@shared/lib/person";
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
  const matches = useProfessionalMatches(reference, initial);
  return (
    <>
      <PaneNote>{professionalMatchText}</PaneNote>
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
              {companyNames(item.companies, item.shared_company_count)}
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
