import {
  professionalIdLabel,
  professionalKinds,
  type ProfessionalSummary,
} from "../../lib/professional";
import type { DirectoryPerson, PersonSearchHit } from "./use-person-search";

const roleLabels = {
  officers: "Amatpersona",
  members: "Dalībnieks",
  stockholders: "Akcionārs",
  beneficial_owners: "Patiesais labuma guvējs",
};

/** The person's page; the query lets it lead back to this search. */
export const personHref = (person: PersonSearchHit, query: string) =>
  `/${"kind" in person ? "professional" : "person"}/${encodeURIComponent(person.reference)}?q=${encodeURIComponent(query)}`;

export const roleNames = (person: DirectoryPerson) =>
  person.role_kinds.map((kind) => roleLabels[kind]).join(" · ");

/** Kinds of licence records that may belong to the same person. */
export const matchedKinds = (person: DirectoryPerson) =>
  person.professional_match_kinds
    .map((kind) => professionalKinds[kind])
    .join(" · ");

/** "Sertifikāts 12-345", under the name each register uses. */
export const professionalNumber = (
  person: Pick<ProfessionalSummary, "kind" | "source_id">,
) => `${professionalIdLabel(person.kind)} ${person.source_id}`;
