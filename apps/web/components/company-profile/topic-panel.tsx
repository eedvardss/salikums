import { Suspense } from "react";
import dynamic from "next/dynamic";
import type { Financial, Profile } from "@shared/lib/types";
import { quarterSection } from "@shared/lib/supplemental";
import { registrySections } from "@shared/lib/company-topics";
import People from "@shared/components/people";
import RegistryView from "@/components/registry-view";
import { Taxes } from "@/components/supplemental-sections";
import { ReportTable } from "./report-table";

// Detail tabs render on demand, so their code loads with the first visit.
const RelationshipGraph = dynamic(
  () => import("@shared/components/relationship-graph"),
);
const CompleteReports = dynamic(() => import("@/components/complete-reports"));
const CompetitorComparison = dynamic(
  () => import("@/components/competitor-comparison"),
);
const CompanyAddress = dynamic(
  () => import("@shared/components/company-address"),
);
const CompanyLicences = dynamic(
  () => import("@shared/components/company-licences"),
);
const CompanyIpRights = dynamic(
  () => import("@shared/components/company-ip-rights"),
);
const CompanyRuralSupport = dynamic(
  () => import("@shared/components/company-rural-support"),
);
const CompanyEnvironment = dynamic(
  () => import("@shared/components/company-environment"),
);
const CompanyStateAid = dynamic(
  () => import("@shared/components/company-state-aid"),
);
const CompanyRecords = dynamic(() => import("@/components/company-records"));
const CompanyVacancies = dynamic(
  () => import("@shared/components/company-vacancies"),
);
const CompanySanctions = dynamic(
  () => import("@shared/components/company-sanctions"),
);
const CompanyProcurement = dynamic(
  () => import("@shared/components/company-procurement"),
);
const CompanyConstruction = dynamic(
  () => import("@/components/company-construction"),
);
const Chronology = dynamic(() => import("@shared/components/chronology"));
const CompanyFunding = dynamic(() =>
  import("@shared/components/company-funding").then(
    (module) => module.CompanyFunding,
  ),
);

/**
 * One detail tab's panel. It stays mounted once opened and is only hidden while
 * another tab is open.
 */
export function TopicPanel({
  topicKey: key,
  hidden,
  data,
  reportType,
  reports,
  reportFocus,
}: {
  topicKey: string;
  hidden: boolean;
  data: Profile;
  /** The finance section's report type; the annual table restarts when it changes. */
  reportType: string;
  /** Every report of that type, newest first. */
  reports: Financial[];
  /** The report preselected in the full statement. */
  reportFocus?: string;
}) {
  const { company, financials, people, taxes, rating } = data,
    id = company.registration_number;
  return (
    <div
      role="tabpanel"
      id={`panel-${key}`}
      aria-labelledby={`tab-${key}`}
      hidden={hidden}
      className="centrs-panel"
    >
      {/* A panel that is still loading suspends here, not to the page's loading
          screen, which would collapse the page and scroll the reader to the top. */}
      <Suspense
        fallback={
          <p className="centrs-panel-loading" role="status">
            Ielādē…
          </p>
        }
      >
        {key === "people" && (
          <>
            <div className="section-title">
              <h2>Cilvēki un īpašnieki</h2>
            </div>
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
            <div className="centrs-full-report">
              <h2>Finanšu pārskats</h2>
              <CompleteReports
                key={reportFocus}
                reports={financials}
                initialId={reportFocus}
              />
            </div>
          </>
        )}
        {key === "tax" && (
          <>
            <h2 className="sr-only">Nodokļi un nodarbinātība</h2>
            <Taxes
              taxes={taxes}
              rating={rating}
              quarterly={data.sections.find((s) => s.id === quarterSection)}
            />
          </>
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
        {key === "registry" && (
          <RegistryView sections={registrySections(data)} />
        )}
      </Suspense>
    </div>
  );
}
