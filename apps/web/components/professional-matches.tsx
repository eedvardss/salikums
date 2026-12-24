"use client";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import ScrollResults from "./scroll-results";
import { useMoreRows } from "@shared/components/use-more-rows";
import {
  professionalKinds,
  type ProfessionalMatch,
  type DataPage,
} from "@shared/lib/professional";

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
  if (!matches.total) return null;
  return (
    <section
      className="professional-matches"
      aria-labelledby="professional-matches-heading"
    >
      <h2 id="professional-matches-heading">
        Profesionālie ieraksti{" "}
        <span className="professional-matches-count">{matches.total}</span>
      </h2>
      <ScrollResults
        label="Saistītie profesionālie ieraksti"
        hasMore={matches.hasMore}
        loading={matches.loading}
        error={matches.error}
        onLoadMore={matches.loadMore}
        resetKey={reference}
      >
        <ul className="person-candidate-list">
          {matches.items.map((item) => (
            <li key={item.reference}>
              <Link
                href={`/professional/${encodeURIComponent(item.reference)}`}
              >
                <span>
                  <strong>
                    {professionalKinds[item.kind]} · {item.source_id}
                  </strong>
                  <small>
                    {item.companies.map((company) => company.name).join(" · ")}
                    {item.shared_company_count > item.companies.length
                      ? ` · +${item.shared_company_count - item.companies.length}`
                      : ""}
                  </small>
                </span>
                <ArrowUpRight size={14} />
              </Link>
            </li>
          ))}
        </ul>
      </ScrollResults>
      <p className="professional-match-explanation">
        Sakritība pēc vārda un uzņēmuma; personas identitāte nav apstiprināta.
      </p>
      {matches.capped && (
        <p className="source-note">
          Precizē meklējumu <Link href="/people">personu meklēšanā</Link>.
        </p>
      )}
    </section>
  );
}
