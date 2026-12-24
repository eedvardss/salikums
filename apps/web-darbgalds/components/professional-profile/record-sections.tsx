import type { ReactNode } from "react";
import { date } from "@shared/lib/format";
import type { ProfessionalOverview } from "@shared/lib/professional";
import ScrollResults from "../scroll-results";
import type { useMoreRows } from "@shared/components/use-more-rows";
import { PaneNote } from "../workbench/pane-parts";
import { RecordList, RecordRow } from "../workbench/record-list";
import { registerPage } from "./professional-sources";

type Profile = ProfessionalOverview["profile"];
type Records = Omit<ReturnType<typeof useMoreRows>, "items">;
/** A growing list of one kind of the profile's records. */
type GrowingList<
  Kind extends "credentials" | "affiliations" | "status_history",
> = Records & { items: ProfessionalOverview[Kind]["items"] };

/** A scrolling list that loads as it is read, ending at the source when capped. */
function RecordResults({
  records,
  label,
  profile,
  children,
}: {
  records: Records;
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

function period(start: string | null, end: string | null) {
  if (start && end) return `${date(start)}–${date(end)}`;
  if (start) return `No ${date(start)}`;
  return end ? `Līdz ${date(end)}` : "";
}

export function CredentialsSection({
  credentials,
  profile,
}: {
  credentials: GrowingList<"credentials">;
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
          aside={[
            item.status,
            !profile.status &&
              item.certificate_status &&
              `Sertifikāts: ${item.certificate_status}`,
            item.scope_number &&
              profile.kind === "surveyor" &&
              `Sertifikāts ${item.scope_number}`,
            item.issued_on && date(item.issued_on),
            item.valid_until && `Derīgs līdz ${date(item.valid_until)}`,
          ]
            .filter(Boolean)
            .join(" · ")}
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
  affiliations: GrowingList<"affiliations">;
  profile: Profile;
}) {
  return (
    <RecordResults
      records={affiliations}
      label="Profesionālās darbības ieraksti"
      profile={profile}
    >
      {affiliations.items.map((item) => {
        const ownNumber =
          profile.kind === "responsible_accountant" &&
          item.employer_registration_number === profile.source_id;
        return (
          <RecordRow
            key={item.id}
            title={item.employer_name}
            href={
              item.company_available &&
              item.company_registration_number &&
              `/company/${item.company_registration_number}`
            }
            aside={period(item.started_on, item.ended_on)}
          >
            {[
              !ownNumber && item.employer_registration_number,
              item.employer_country !== "LV" && item.employer_country,
              item.scope,
            ]
              .filter(Boolean)
              .join(" · ")}
          </RecordRow>
        );
      })}
    </RecordResults>
  );
}

export function StatusHistorySection({
  history,
  profile,
}: {
  history: GrowingList<"status_history">;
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
