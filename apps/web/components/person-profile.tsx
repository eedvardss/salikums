"use client";
import { useState } from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import { ArrowLeft, ChevronDown, Info } from "lucide-react";
import type { PersonOverview } from "@shared/lib/types";
import { number } from "@shared/lib/format";
import { companyShortName } from "@shared/lib/company-title";
import { PersonCompanies } from "./person-profile/person-companies";
import { PersonNetwork } from "./person-profile/person-network";
import { PersonCandidates } from "./person-profile/person-candidates";
import { PersonSources } from "./person-profile/person-sources";
import ProfessionalMatches from "./professional-matches";
import PersonSanctions from "@shared/components/person-profile/person-sanctions";
import ScrollResults from "./scroll-results";
import { useMoreRows } from "@shared/components/use-more-rows";

// Loaded with the first opening, like the company profile's detail tabs.
const Chronology = dynamic(() => import("@shared/components/chronology"));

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
  const associations = companies.items;
  return (
    <main id="main" className="profile person-profile">
      <nav className="profile-breadcrumb" aria-label="Atpakaļ">
        <Link
          href={
            searchQuery
              ? `/people?q=${encodeURIComponent(searchQuery)}`
              : "/people"
          }
        >
          <ArrowLeft size={15} />
          Personu meklēšana
        </Link>
        <Link href={`/company/${data.origin_company.registration_number}`}>
          {companyShortName(data.origin_company.name)}
        </Link>
      </nav>
      <section className="person-heading">
        <h1>{data.name}</h1>
        <p className="person-match-note">
          <Info size={14} />
          {data.match_method === "name_mask"
            ? "Lomas sasaistītas pēc vārda un papildu avota datiem."
            : "Šim ierakstam nepietiek datu citu lomu drošai sasaistīšanai."}
        </p>
      </section>
      <p className="person-summary">
        {number(data.company_count)}{" "}
        {data.company_count === 1 ? "uzņēmums" : "uzņēmumi"}
        {activeCountText(data)}
        {" · "}
        {number(data.role_count)} lomu ieraksti
      </p>
      <div className="person-card">
        {data.company_count > 0 && (
          <section
            className="person-network-section"
            aria-labelledby="person-network-heading"
          >
            <h2 id="person-network-heading">Saistību grafiks</h2>
            <PersonNetwork data={{ ...data, associations }} />
          </section>
        )}
        <section
          className="person-companies"
          aria-labelledby="person-companies-heading"
        >
          <h2 id="person-companies-heading">Uzņēmumi un lomas</h2>
          <ScrollResults
            label="Personas uzņēmumi un lomas"
            hasMore={companies.hasMore}
            loading={companies.loading}
            error={companies.error}
            onLoadMore={companies.loadMore}
            resetKey={data.reference}
          >
            <PersonCompanies associations={associations} />
          </ScrollResults>
          {companies.capped && (
            <p className="source-note">
              Pārējos uzņēmumus atrodi{" "}
              <Link href="/companies">uzņēmumu meklēšanā</Link>.
            </p>
          )}
        </section>
        <PersonChronology personUrl={personUrl} />
        <PersonSanctions reference={data.reference} />
        {data.professional_matches?.total > 0 && (
          <ProfessionalMatches
            reference={data.reference}
            initial={data.professional_matches}
          />
        )}
        {data.candidates.total > 0 && (
          <PersonCandidates data={data} personUrl={personUrl} />
        )}
        <PersonSources data={data} />
      </div>
    </main>
  );
}

/** Roles by date; requested only once the reader opens it. */
function PersonChronology({ personUrl }: { personUrl: string }) {
  const [opened, setOpened] = useState(false);
  return (
    <details
      className="disclosure person-chronology"
      onToggle={(event) => {
        if (event.currentTarget.open) setOpened(true);
      }}
    >
      <summary>
        <div>
          <h2>Hronoloģija</h2>
          <p>Lomas pa datumiem, jaunākās vispirms</p>
        </div>
        <ChevronDown size={20} />
      </summary>
      <div className="disclosure-content">
        {opened && (
          <Chronology
            endpoint={`${personUrl}/chronology`}
            subject="person"
            showTitle={false}
          />
        )}
      </div>
    </details>
  );
}
