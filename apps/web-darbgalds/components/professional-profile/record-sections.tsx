import type { ReactNode } from "react";
import { date } from "@shared/lib/format";
import {
  credentialFacts,
  employerFacts,
  employmentPeriod,
  registerPage,
  type ProfessionalOverview,
} from "@shared/lib/professional";
import ScrollResults from "@shared/components/scroll-results";
import type { ProfessionalRecords } from "@shared/components/use-professional-records";
import { PaneNote } from "../workbench/pane-parts";
import { RecordList, RecordRow } from "../workbench/record-list";

type Profile = ProfessionalOverview["profile"];

/** A scrolling list that loads as it is read, ending at the source when capped. */
function RecordResults({
  records,
  label,
  profile,
  children,
}: {
  records: Omit<ProfessionalRecords[keyof ProfessionalRecords], "items">;
  label: string;
  profile: Profile;
  children: ReactNode;
}) {
  return (
    <>
      <ScrollResults
        flow
        label={label}
        hasMore={records.hasMore}
        loading={records.loading}
        error={records.error}
        onLoadMore={records.loadMore}
        resetKey={profile.reference}
      >
        <RecordList>{children}</RecordList>
      </ScrollResults>
      {records.capped && (
        <PaneNote>
          Pilns saraksts pieejams{" "}
          <a href={registerPage(profile)} target="_blank" rel="noreferrer">
            datu avotā
          </a>
          .
        </PaneNote>
      )}
    </>
  );
}

export function CredentialsSection({
  credentials,
  profile,
}: {
  credentials: ProfessionalRecords["credentials"];
  profile: Profile;
}) {
  return (
    <RecordResults
      records={credentials}
      label="Kvalifikācijas ieraksti"
      profile={profile}
    >
      {credentials.items.map((item) => (
        <RecordRow
          key={item.id}
          title={item.scope || "Sertifikāts"}
          aside={credentialFacts(item, profile).join(" · ")}
        >
          {item.issuer_name}
        </RecordRow>
      ))}
    </RecordResults>
  );
}

export function AffiliationsSection({
  affiliations,
  profile,
}: {
  affiliations: ProfessionalRecords["affiliations"];
  profile: Profile;
}) {
  return (
    <RecordResults
      records={affiliations}
      label="Profesionālās darbības ieraksti"
      profile={profile}
    >
      {affiliations.items.map((item) => (
        <RecordRow
          key={item.id}
          title={item.employer_name}
          href={
            item.company_available &&
            item.company_registration_number &&
            `/company/${item.company_registration_number}`
          }
          aside={employmentPeriod(item)}
        >
          {[...employerFacts(item, profile), item.scope]
            .filter(Boolean)
            .join(" · ")}
        </RecordRow>
      ))}
    </RecordResults>
  );
}

export function StatusHistorySection({
  history,
  profile,
}: {
  history: ProfessionalRecords["history"];
  profile: Profile;
}) {
  return (
    <RecordResults
      records={history}
      label="Profesionālā statusa vēsture"
      profile={profile}
    >
      {history.items.map((item) => (
        <RecordRow
          key={item.id}
          title={item.status || "Statusa ieraksts"}
          aside={date(item.changed_on || item.decision_on)}
        >
          {item.scope}
        </RecordRow>
      ))}
    </RecordResults>
  );
}
