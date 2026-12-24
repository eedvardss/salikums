"use client";
import { useState } from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import type { PersonOverview } from "@shared/lib/types";
import { number, plural } from "@shared/lib/format";
import { companyShortName } from "@shared/lib/company-title";
import ScrollResults from "../scroll-results";
import { useMoreRows } from "@shared/components/use-more-rows";
import PaneHeader from "../workbench/pane-header";
import { PaneBody, PaneNote } from "../workbench/pane-parts";
import { RailSections } from "../workbench/rail";
import RecordHeader from "../workbench/record-header";
import { CompanySections } from "../workbench/section-links";
import Workbench from "../workbench/workbench";
import { PersonCandidates } from "./person-candidates";
import { PersonCompanies } from "./person-companies";
import { PersonNetwork } from "./person-network";
import PersonSanctions from "@shared/components/person-profile/person-sanctions";
import { PersonSources } from "./person-sources";
import ProfessionalMatches from "./professional-matches";

// Loaded with the first opening, like the company profile's detail tabs.
const Chronology = dynamic(() => import("@shared/components/chronology"));

const sectionTitles = {
  companies: "Uzņēmumi un lomas",
  network: "Saistību grafiks",
  chronology: "Hronoloģija",
  professional: "Profesionālie ieraksti",
  candidates: "Vārda sakritības",
};
type Section = keyof typeof sectionTitles;

/** " (visi aktīvi)" when all of them are, otherwise how many are. */
function activeCountText(data: PersonOverview) {
  const { company_count: total, active_company_count: active } = data;
  if (active === total) return total > 1 ? " (visi aktīvi)" : " (aktīvs)";
  return ` · ${number(active)} aktīvi`;
}

/** A person's page: the companies and roles linked to them, and near matches apart. */
export default function PersonProfile({
  data,
  searchQuery = "",
}: {
  data: PersonOverview;
  searchQuery?: string;
}) {
  const [section, setSection] = useState<Section>("companies");
  const personUrl = `/api/v1/people/${encodeURIComponent(data.reference)}`;
  const companies = useMoreRows({
    initial: {
      items: data.associations,
      total: data.company_count,
      offset: data.offset,
    },
    url: (offset) => `${personUrl}?limit=${data.limit}&offset=${offset}`,
    pageOf: (next: PersonOverview) => ({
      items: next.associations,
      total: next.company_count,
    }),
    itemKey: (entry) => entry.company.registration_number,
    errorMessage: "Neizdevās ielādēt pārējos uzņēmumus. Mēģini vēlreiz.",
  });
  const counts: Partial<Record<Section, number>> = {
    companies: data.company_count,
    professional: data.professional_matches?.total ?? 0,
    candidates: data.candidates.total,
  };
  const sections = (Object.keys(sectionTitles) as Section[]).filter(
    (id) =>
      id === "companies" ||
      (id === "network" ? data.company_count > 0 : counts[id] !== 0),
  );
  return (
    <Workbench
      railLabel="Sadaļas"
      workLabel={sectionTitles[section]}
      sideLabel="Avoti"
      side={<PersonSources data={data} />}
      lead={
        <RecordHeader
          title={data.name}
          back={{
            href: searchQuery
              ? `/people?q=${encodeURIComponent(searchQuery)}`
              : "/people",
            label: "Personu meklēšana",
          }}
        >
          <span>
            {number(data.company_count)}{" "}
            {plural(data.company_count, "uzņēmums", "uzņēmumi")}
            {activeCountText(data)}
          </span>
          <span>{number(data.role_count)} lomu ieraksti</span>
          <Link href={`/company/${data.origin_company.registration_number}`}>
            {companyShortName(data.origin_company.name)}
          </Link>
        </RecordHeader>
      }
      rail={
        <>
          <RailSections
            title="Pārskats"
            value={section}
            onChange={(next) => setSection(next as Section)}
            options={sections.map((id) => ({
              value: id,
              label: sectionTitles[id],
              count: counts[id],
            }))}
          />
          <CompanySections current={null} />
        </>
      }
    >
      <PaneHeader level={2} title={sectionTitles[section]} />
      {section === "companies" && (
        <>
          <PersonSanctions reference={data.reference} />
          <ScrollResults
            flow
            label="Personas uzņēmumi un lomas"
            hasMore={companies.hasMore}
            loading={companies.loading}
            error={companies.error}
            onLoadMore={companies.loadMore}
            resetKey={data.reference}
          >
            <PersonCompanies associations={companies.items} />
          </ScrollResults>
          {companies.capped && (
            <PaneNote>
              Pārējos uzņēmumus atrodi{" "}
              <Link href="/companies">uzņēmumu meklēšanā</Link>.
            </PaneNote>
          )}
        </>
      )}
      {section === "network" && (
        <PersonNetwork data={{ ...data, associations: companies.items }} />
      )}
      {section === "chronology" && (
        <PaneBody>
          <Chronology
            endpoint={`${personUrl}/chronology`}
            subject="person"
            showTitle={false}
          />
        </PaneBody>
      )}
      {section === "professional" && (
        <ProfessionalMatches
          reference={data.reference}
          initial={data.professional_matches}
        />
      )}
      {section === "candidates" && (
        <PersonCandidates data={data} personUrl={personUrl} />
      )}
    </Workbench>
  );
}
