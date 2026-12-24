import { Suspense } from "react";
import dynamic from "next/dynamic";
import type { Financial, Profile } from "../../lib/types";
import { quarterSection } from "../../lib/supplemental";
import { registrySections } from "../../lib/company-topics";
import {
  CompanyConstruction,
  CompanyRecords,
  CompanyTaxes,
  loadingClass,
  RegistryView,
  ReportTable,
} from "@design/topics";
import People from "../people";
import { TabTitle } from "../company-tab-ui";

// Detail tabs render on demand, so their code loads with the first visit.
const RelationshipGraph = dynamic(() => import("../relationship-graph"));
const CompleteReports = dynamic(() => import("../complete-reports"));
const CompetitorComparison = dynamic(() => import("../competitor-comparison"));
const CompanyAddress = dynamic(() => import("../company-address"));
const CompanyLicences = dynamic(() => import("../company-licences"));
const CompanyIpRights = dynamic(() => import("../company-ip-rights"));
const CompanyRuralSupport = dynamic(() => import("../company-rural-support"));
const CompanyEnvironment = dynamic(() => import("../company-environment"));
const CompanyStateAid = dynamic(() => import("../company-state-aid"));
const CompanyVacancies = dynamic(() => import("../company-vacancies"));
const CompanySanctions = dynamic(() => import("../company-sanctions"));
const CompanyProcurement = dynamic(() => import("../company-procurement"));
const Chronology = dynamic(() => import("../chronology"));
const CompanyFunding = dynamic(() =>
  import("../company-funding").then((module) => module.CompanyFunding),
);

type TopicContentProps = {
  topicKey: string;
  data: Profile;
  /** The finance section's report type; the annual table restarts when it changes. */
  reportType: string;
  /** Every report of that type, newest first. */
  reports: Financial[];
  /** The report preselected in the full statement. */
  reportFocus?: string;
};

/** The records of one topic. */
export function TopicContent({
  topicKey: key,
  data,
  reportType,
  reports,
  reportFocus,
}: TopicContentProps) {
  const { company, financials, people, taxes, rating } = data,
    id = company.registration_number;
  return (
    // A panel that is still loading suspends here, not to the page's loading
    // screen, which would collapse the page and scroll the reader to the top.
    <Suspense
      fallback={
        <p className={loadingClass} role="status">
          Ielādē…
        </p>
      }
    >
      {key === "people" && (
        <>
          <TabTitle>Cilvēki un īpašnieki</TabTitle>
          <People
            groups={people.groups}
            withheld={people.withheld}
            company={id}
          />
        </>
      )}
      {key === "graph" && (
        <>
          <h2 className="sr-only">Uzņēmuma saistības</h2>
          <RelationshipGraph id={id} />
        </>
      )}
      {key === "chronology" && (
        <Chronology
          endpoint={`/api/v1/companies/${id}/chronology`}
          subject="company"
        />
      )}
      {key === "reports" && (
        <>
          <ReportTable key={reportType} reports={reports} company={id} />
          <CompleteReports
            key={reportFocus}
            reports={financials}
            initialId={reportFocus}
          />
        </>
      )}
      {key === "tax" && (
        <CompanyTaxes
          taxes={taxes}
          rating={rating}
          quarterly={data.sections.find((s) => s.id === quarterSection)}
        />
      )}
      {key === "contracts" && (
        <CompanyProcurement
          company={id}
          contracts={data.sections.find((s) => s.id === "eis_contracts")}
        />
      )}
      {key === "construction" && <CompanyConstruction company={id} />}
      {key === "funding" && <CompanyFunding company={id} />}
      {key === "competitors" && (
        <CompetitorComparison company={company} reports={financials} />
      )}
      {key === "address" && <CompanyAddress company={id} />}
      {key === "licences" && <CompanyLicences company={id} />}
      {key === "trademarks" && <CompanyIpRights company={id} />}
      {key === "rural" && <CompanyRuralSupport company={id} />}
      {key === "environment" && <CompanyEnvironment company={id} />}
      {key === "state-aid" && <CompanyStateAid company={id} />}
      {key === "records" && <CompanyRecords company={id} />}
      {key === "vacancies" && <CompanyVacancies company={id} />}
      {key === "sanctions" && <CompanySanctions company={id} />}
      {key === "registry" && <RegistryView sections={registrySections(data)} />}
    </Suspense>
  );
}
