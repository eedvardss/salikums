import Link from "next/link";
import type { PersonOverview } from "@shared/lib/types";
import { number } from "@shared/lib/format";
import ScrollResults from "@shared/components/scroll-results";
import { usePersonCandidates } from "@shared/components/person-profile/use-person-records";
import { PaneNote } from "../workbench/pane-parts";
import { RecordList, RecordRow } from "../workbench/record-list";

/** People of the same name who could not be tied to this person's roles. */
export function PersonCandidates({ data }: { data: PersonOverview }) {
  const candidates = usePersonCandidates(data);
  return (
    <>
      <PaneNote>
        Nav iekļautas uzņēmumu skaitā vai grafikā. Var attiekties uz citām
        personām.
      </PaneNote>
      <ScrollResults
        flow
        label="Iespējamās personas vārda sakritības"
        hasMore={candidates.hasMore}
        loading={candidates.loading}
        error={candidates.error}
        onLoadMore={candidates.loadMore}
        resetKey={data.reference}
      >
        <RecordList>
          {candidates.items.map((candidate, index) => (
            <RecordRow
              key={candidate.reference}
              title={candidate.name}
              href={`/person/${encodeURIComponent(candidate.reference)}`}
              aside={
                candidate.company_count > 1 &&
                `${number(candidate.company_count)} uzņēmumi`
              }
              rowProps={{ "data-row": index }}
            >
              {candidate.company_name}
            </RecordRow>
          ))}
        </RecordList>
      </ScrollResults>
      {candidates.capped && (
        <PaneNote>
          Precizē meklējumu <Link href="/people">personu meklēšanā</Link>.
        </PaneNote>
      )}
    </>
  );
}
