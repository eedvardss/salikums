import Link from "next/link";
import type { PersonOverview } from "@shared/lib/types";
import { number } from "@shared/lib/format";
import ScrollResults from "../scroll-results";
import { useMoreRows } from "@shared/components/use-more-rows";
import { PaneNote } from "../workbench/pane-parts";
import { RecordList, RecordRow } from "../workbench/record-list";

/** People of the same name who could not be tied to this person's roles. */
export function PersonCandidates({
  data,
  personUrl,
}: {
  data: PersonOverview;
  /** The person's API address. */
  personUrl: string;
}) {
  const candidates = useMoreRows({
    initial: data.candidates,
    url: (offset) => `${personUrl}?limit=1&candidate_offset=${offset}`,
    pageOf: (next: PersonOverview) => next.candidates,
    itemKey: (candidate) => candidate.reference,
    errorMessage: "Neizdevās ielādēt sakritības. Mēģini vēlreiz.",
  });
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
