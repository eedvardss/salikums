import type { ReactNode } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { professionalKinds } from "@shared/lib/professional";
import { companyNames, professionalMatchText } from "@shared/lib/person";
import {
  matchedKinds,
  personHref,
  professionalNumber,
  roleNames,
} from "@shared/components/people-search/person-hit";
import type { PersonSearchHit } from "@shared/components/people-search/use-person-search";

/** One found person: name, roles and companies, or licence kind and number. */
export default function PersonSearchRow({
  person,
  query,
}: {
  person: PersonSearchHit;
  /** Carried to the profile, so it can lead back to this search. */
  query: string;
}) {
  if ("kind" in person)
    return (
      <PersonRowLink person={person} query={query} aside={person.status}>
        <p className="person-result-roles">{professionalKinds[person.kind]}</p>
        <p className="person-result-companies">{professionalNumber(person)}</p>
      </PersonRowLink>
    );
  return (
    <PersonRowLink
      person={person}
      query={query}
      aside={
        <>
          {person.company_count}{" "}
          {person.company_count === 1 ? "uzņēmums" : "uzņēmumi"}
        </>
      }
    >
      <p className="person-result-roles">{roleNames(person)}</p>
      {person.professional_match_count > 0 && (
        <p className="person-result-roles" title={professionalMatchText}>
          Saistīts ieraksts · {matchedKinds(person)}
        </p>
      )}
      <p className="person-result-companies">
        {companyNames(person.companies, person.company_count)}
      </p>
    </PersonRowLink>
  );
}

function PersonRowLink({
  person,
  query,
  aside,
  children,
}: {
  person: PersonSearchHit;
  query: string;
  aside: ReactNode;
  children: ReactNode;
}) {
  return (
    <Link href={personHref(person, query)}>
      <div className="result-body">
        <h2>{person.name}</h2>
        {children}
      </div>
      <span className="person-result-count">{aside}</span>
      <ArrowRight className="result-arrow" size={18} />
    </Link>
  );
}
