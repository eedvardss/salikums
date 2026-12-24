"use client";

import Link from "next/link";
import { ArrowLeft, ArrowUpRight } from "lucide-react";
import { useProfessionalRecords } from "@shared/components/use-professional-records";
import { peopleSearchHref } from "@shared/lib/person";
import {
  professionalKinds,
  professionalIdLabel,
  issuedText,
  registerPage,
  type ProfessionalOverview,
} from "@shared/lib/professional";
import {
  AffiliationsSection,
  CredentialsSection,
  StatusHistorySection,
} from "./professional-profile/record-sections";
import { ProfessionalSources } from "./professional-profile/professional-sources";

/** One professional-register entry: qualification, employers and past statuses. */
export default function ProfessionalProfile({
  data,
  searchQuery,
}: {
  data: ProfessionalOverview;
  searchQuery: string;
}) {
  const profile = data.profile;
  const { credentials, affiliations, history } = useProfessionalRecords(data);
  const sourcePage = registerPage(profile);
  return (
    <main id="main" className="profile person-profile professional-profile">
      <nav className="profile-breadcrumb" aria-label="Atpakaļ">
        <Link href={peopleSearchHref(searchQuery)}>
          <ArrowLeft size={15} />
          Personu meklēšana
        </Link>
        <a href={sourcePage} target="_blank" rel="noreferrer">
          Datu avots
          <ArrowUpRight size={13} />
        </a>
      </nav>
      <ProfessionalHeading profile={profile} />
      {credentials.total > 0 && (
        <CredentialsSection credentials={credentials} profile={profile} />
      )}
      {affiliations.total > 0 && (
        <AffiliationsSection affiliations={affiliations} profile={profile} />
      )}
      {history.total > 0 && (
        <StatusHistorySection history={history} profile={profile} />
      )}
      <ProfessionalSources
        profile={profile}
        credentials={credentials.items}
        affiliations={affiliations.items}
        history={history.items}
      />
    </main>
  );
}

function ProfessionalHeading({
  profile,
}: {
  profile: ProfessionalOverview["profile"];
}) {
  return (
    <section className="person-heading">
      <p className="eyebrow">{professionalKinds[profile.kind]}</p>
      <h1>{profile.name}</h1>
      <div className="professional-meta">
        <span>
          {professionalIdLabel(profile.kind)} {profile.source_id}
        </span>
        {profile.status && (
          <span
            className={
              profile.status.toLocaleLowerCase("lv") === "aktīvs"
                ? "professional-active"
                : ""
            }
          >
            {profile.status}
          </span>
        )}
        {profile.issued_on && <span>{issuedText(profile)}</span>}
      </div>
    </section>
  );
}
