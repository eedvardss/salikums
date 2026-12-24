import type { ReactNode } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import {
  professionalIdLabel,
  professionalKinds,
} from "@shared/lib/professional";
import type {
  DirectoryPerson,
  PersonSearchHit,
} from "@shared/components/people-search/use-person-search";

const roleLabels = {
  officers: "Amatpersona",
  members: "Dalībnieks",
  stockholders: "Akcionārs",
  beneficial_owners: "Patiesais labuma guvējs",
};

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
      <PersonRowLink
        page="professional"
        person={person}
        query={query}
        aside={person.status}
      >
        <p className="person-result-roles">{professionalKinds[person.kind]}</p>
        <p className="person-result-companies">
          {`${professionalIdLabel(person.kind)} ${person.source_id}`}
        </p>
      </PersonRowLink>
    );
  return (
    <PersonRowLink
      page="person"
      person={person}
      query={query}
      aside={
        <>
          {person.company_count}{" "}
          {person.company_count === 1 ? "uzņēmums" : "uzņēmumi"}
        </>
      }
    >
      <p className="person-result-roles">
        {person.role_kinds.map((kind) => roleLabels[kind]).join(" · ")}
      </p>
      {person.professional_match_count > 0 && (
        <p
          className="person-result-roles"
          title="Sakritība pēc vārda un uzņēmuma; personas identitāte nav apstiprināta."
        >
          Saistīts ieraksts ·{" "}
          {person.professional_match_kinds
            .map((kind) => professionalKinds[kind])
            .join(" · ")}
        </p>
      )}
      <p className="person-result-companies">
        {person.companies.map((company) => company.name).join(" · ")}
        {hiddenCompaniesText(person)}
      </p>
    </PersonRowLink>
  );
}

function PersonRowLink({
  page,
  person,
  query,
  aside,
  children,
}: {
  page: "person" | "professional";
  person: PersonSearchHit;
  query: string;
  aside: ReactNode;
  children: ReactNode;
}) {
  return (
    <Link
      href={`/${page}/${encodeURIComponent(person.reference)}?q=${encodeURIComponent(query)}`}
    >
      <div className="result-body">
        <h2>{person.name}</h2>
        {children}
      </div>
      <span className="person-result-count">{aside}</span>
      <ArrowRight className="result-arrow" size={18} />
    </Link>
  );
}

/** " · +4" when the person has more companies than the row lists. */
function hiddenCompaniesText(person: DirectoryPerson) {
  const hidden = person.company_count - person.companies.length;
  return hidden > 0 ? ` · +${hidden}` : "";
}
