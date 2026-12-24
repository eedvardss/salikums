import Link from "next/link";
import { ArrowUpRight, ChevronDown } from "lucide-react";
import type { PersonOverview } from "@shared/lib/types";
import { number } from "@shared/lib/format";
import ScrollResults from "../scroll-results";
import { useMoreRows } from "@shared/components/use-more-rows";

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
    <details className="disclosure person-candidates">
      <summary>
        <div>
          <h2>Iespējamās vārda sakritības · {number(data.candidates.total)}</h2>
        </div>
        <ChevronDown size={20} />
      </summary>
      <div className="disclosure-content">
        <p className="empty-inline">
          Nav iekļautas uzņēmumu skaitā vai grafikā. Var attiekties uz citām
          personām.
        </p>
        <ScrollResults
          label="Iespējamās personas vārda sakritības"
          hasMore={candidates.hasMore}
          loading={candidates.loading}
          error={candidates.error}
          onLoadMore={candidates.loadMore}
          resetKey={data.reference}
        >
          <ul className="person-candidate-list">
            {candidates.items.map((candidate) => (
              <li key={candidate.reference}>
                <Link
                  href={`/person/${encodeURIComponent(candidate.reference)}`}
                >
                  <span>
                    <strong>{candidate.name}</strong>
                    <small>
                      {candidate.company_name}
                      {candidate.company_count > 1
                        ? ` · ${number(candidate.company_count)} uzņēmumi`
                        : ""}
                    </small>
                  </span>
                  <ArrowUpRight size={14} />
                </Link>
              </li>
            ))}
          </ul>
        </ScrollResults>
        {candidates.capped && (
          <p className="source-note">
            Precizē meklējumu <Link href="/people">personu meklēšanā</Link>.
          </p>
        )}
      </div>
    </details>
  );
}
