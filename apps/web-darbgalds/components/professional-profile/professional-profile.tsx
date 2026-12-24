"use client";

import { useState } from "react";
import { date } from "@shared/lib/format";
import { useMoreRows } from "@shared/components/use-more-rows";
import {
  professionalKinds,
  professionalIdLabel,
  type ProfessionalOverview,
} from "@shared/lib/professional";
import PaneHeader from "../workbench/pane-header";
import { PaneEmpty } from "../workbench/pane-parts";
import { RailSections } from "../workbench/rail";
import RecordHeader from "../workbench/record-header";
import { CompanySections } from "../workbench/section-links";
import Workbench from "../workbench/workbench";
import {
  AffiliationsSection,
  CredentialsSection,
  StatusHistorySection,
} from "./record-sections";
import { ProfessionalSources, registerPage } from "./professional-sources";

const sectionTitles = {
  credentials: "Kvalifikācija",
  affiliations: "Profesionālā darbība",
  history: "Statusa vēsture",
};
type Section = keyof typeof sectionTitles;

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
  const sections: { id: Section; count: number }[] = (
    [
      { id: "credentials", count: credentials.total },
      { id: "affiliations", count: affiliations.total },
      { id: "history", count: history.total },
    ] as const
  ).filter(({ count }) => count > 0);
  const [section, setSection] = useState(sections[0]?.id ?? "credentials");
  return (
    <Workbench
      railLabel="Sadaļas"
      workLabel={sectionTitles[section]}
      sideLabel="Avoti"
      side={
        <ProfessionalSources
          profile={profile}
          credentials={credentials.items}
          affiliations={affiliations.items}
          history={history.items}
        />
      }
      lead={<ProfessionalHeading profile={profile} searchQuery={searchQuery} />}
      rail={
        <>
          <RailSections
            title="Pārskats"
            value={section}
            onChange={(next) => setSection(next as Section)}
            options={sections.map(({ id, count }) => ({
              value: id,
              label: sectionTitles[id],
              count,
            }))}
          />
          <CompanySections current={null} />
        </>
      }
    >
      <PaneHeader level={2} title={sectionTitles[section]} />
      {!sections.length && (
        <PaneEmpty title="Papildu ierakstu nav">
          Reģistrā par šo ierakstu nav kvalifikācijas, darbības vai statusa
          vēstures datu.
        </PaneEmpty>
      )}
      {section === "credentials" && credentials.total > 0 && (
        <CredentialsSection credentials={credentials} profile={profile} />
      )}
      {section === "affiliations" && (
        <AffiliationsSection affiliations={affiliations} profile={profile} />
      )}
      {section === "history" && (
        <StatusHistorySection history={history} profile={profile} />
      )}
    </Workbench>
  );
}

function ProfessionalHeading({
  profile,
  searchQuery,
}: {
  profile: ProfessionalOverview["profile"];
  searchQuery: string;
}) {
  return (
    <RecordHeader
      title={profile.name}
      note={professionalKinds[profile.kind]}
      back={{
        href: `/people${searchQuery ? `?q=${encodeURIComponent(searchQuery)}` : ""}`,
        label: "Personu meklēšana",
      }}
    >
      <span>
        {professionalIdLabel(profile.kind)} {profile.source_id}
      </span>
      {profile.status && <span>{profile.status}</span>}
      {profile.issued_on && (
        <span>
          {profile.kind === "construction_inspector"
            ? "Reģistrēts"
            : "Izsniegts"}{" "}
          {date(profile.issued_on)}
          {profile.ended_on ? `–${date(profile.ended_on)}` : ""}
        </span>
      )}
      <a href={registerPage(profile)} target="_blank" rel="noreferrer">
        Datu avots
      </a>
    </RecordHeader>
  );
}
