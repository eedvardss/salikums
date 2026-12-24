"use client";

import Link from "next/link";
import { ArrowLeft, ArrowUpRight } from "lucide-react";
import { date } from "@shared/lib/format";
import { useMoreRows } from "@shared/components/use-more-rows";
import {
  professionalKinds,
  professionalIdLabel,
  type ProfessionalOverview,
} from "@shared/lib/professional";
import {
  AffiliationsSection,
  CredentialsSection,
  StatusHistorySection,
} from "./professional-profile/record-sections";
import {
  ProfessionalSources,
  registerPage,
} from "./professional-profile/professional-sources";

/** One professional-register entry: qualification, employers and past statuses. */
export default function ProfessionalProfile({
  data,
  searchQuery,
}: {
  data: ProfessionalOverview;
  searchQuery: string;
}) {
  const profile = data.profile;
  const pageUrl = (parameter: string) => (offset: number) =>
    `/api/v1/professionals/${encodeURIComponent(profile.reference)}?limit=20&${parameter}=${offset}`;
  const errorMessage = "Neizdevās ielādēt ierakstus.";
  const credentials = useMoreRows({
    initial: data.credentials,
    url: pageUrl("credential_offset"),
    pageOf: (next: ProfessionalOverview) => next.credentials,
    itemKey: (item) => item.id,
    errorMessage,
  });
  const affiliations = useMoreRows({
    initial: data.affiliations,
    url: pageUrl("affiliation_offset"),
    pageOf: (next: ProfessionalOverview) => next.affiliations,
    itemKey: (item) => item.id,
    errorMessage,
  });
  const history = useMoreRows({
    initial: data.status_history,
    url: pageUrl("history_offset"),
    pageOf: (next: ProfessionalOverview) => next.status_history,
    itemKey: (item) => item.id,
    errorMessage,
  });
  const sourcePage = registerPage(profile);
  return (
    <main id="main" className="profile person-profile professional-profile">
      <nav className="profile-breadcrumb" aria-label="Atpakaļ">
        <Link
          href={`/people${searchQuery ? `?q=${encodeURIComponent(searchQuery)}` : ""}`}
        >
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
        {profile.issued_on && (
          <span>
            {profile.kind === "construction_inspector"
              ? "Reģistrēts"
              : "Izsniegts"}{" "}
            {date(profile.issued_on)}
            {profile.ended_on ? `–${date(profile.ended_on)}` : ""}
          </span>
        )}
      </div>
    </section>
  );
}
