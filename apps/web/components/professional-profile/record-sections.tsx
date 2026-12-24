import type { ReactNode } from "react";
import Link from "next/link";
import { ArrowUpRight, ChevronDown } from "lucide-react";
import { date } from "@shared/lib/format";
import type { ProfessionalOverview } from "@shared/lib/professional";
import ScrollResults from "../scroll-results";
import type { useMoreRows } from "@shared/components/use-more-rows";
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
        label={label}
        hasMore={records.hasMore}
        loading={records.loading}
        error={records.error}
        onLoadMore={records.loadMore}
        resetKey={profile.reference}
      >
        {children}
      </ScrollResults>
      {records.capped && (
        <p className="source-note">
          Pilns saraksts pieejams{" "}
          <a href={registerPage(profile)} target="_blank" rel="noreferrer">
            datu avotā
          </a>
          .
        </p>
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
    <section
      className="professional-section"
      aria-labelledby="qualification-title"
    >
      <h2 id="qualification-title">Kvalifikācija</h2>
      <RecordResults
        records={credentials}
        label="Kvalifikācijas ieraksti"
        profile={profile}
      >
        <ul className="professional-record-list">
          {credentials.items.map((item) => (
            <li key={item.id}>
              <div>
                <h3>{item.scope || "Sertifikāts"}</h3>
                {item.issuer_name && <p>{item.issuer_name}</p>}
              </div>
              <div className="professional-record-meta">
                {item.status && <span>{item.status}</span>}
                {!profile.status && item.certificate_status && (
                  <span>Sertifikāts: {item.certificate_status}</span>
                )}
                {item.scope_number && profile.kind === "surveyor" && (
                  <span>Sertifikāts {item.scope_number}</span>
                )}
                {item.issued_on && <span>{date(item.issued_on)}</span>}
                {item.valid_until && (
                  <span>Derīgs līdz {date(item.valid_until)}</span>
                )}
              </div>
            </li>
          ))}
        </ul>
      </RecordResults>
    </section>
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
    <section
      className="professional-section"
      aria-labelledby="employment-title"
    >
      <h2 id="employment-title">Profesionālā darbība</h2>
      <RecordResults
        records={affiliations}
        label="Profesionālās darbības ieraksti"
        profile={profile}
      >
        <ul className="professional-record-list">
          {affiliations.items.map((item) => {
            const employerDetails = [
              profile.kind === "responsible_accountant" &&
              item.employer_registration_number === profile.source_id
                ? null
                : item.employer_registration_number,
              item.employer_country !== "LV" ? item.employer_country : null,
            ]
              .filter(Boolean)
              .join(" · ");
            return (
              <li key={item.id}>
                <div>
                  <h3>
                    {item.company_available &&
                    item.company_registration_number ? (
                      <Link
                        href={`/company/${item.company_registration_number}`}
                      >
                        {item.employer_name}
                        <ArrowUpRight size={13} />
                      </Link>
                    ) : (
                      item.employer_name
                    )}
                  </h3>
                  {employerDetails && <p>{employerDetails}</p>}
                  {item.scope && <p>{item.scope}</p>}
                </div>
                <div className="professional-record-meta">
                  <span>{period(item.started_on, item.ended_on)}</span>
                </div>
              </li>
            );
          })}
        </ul>
      </RecordResults>
    </section>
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
    <details className="disclosure professional-history">
      <summary>
        <div>
          <h2>
            Statusa vēsture <span className="count-badge">{history.total}</span>
          </h2>
        </div>
        <ChevronDown size={20} />
      </summary>
      <div className="disclosure-content">
        <RecordResults
          records={history}
          label="Profesionālā statusa vēsture"
          profile={profile}
        >
          <ul className="professional-record-list">
            {history.items.map((item) => (
              <li key={item.id}>
                <div>
                  <h3>{item.status || "Statusa ieraksts"}</h3>
                  {item.scope && <p>{item.scope}</p>}
                </div>
                <div className="professional-record-meta">
                  <span>{date(item.changed_on || item.decision_on)}</span>
                </div>
              </li>
            ))}
          </ul>
        </RecordResults>
      </div>
    </details>
  );
}
