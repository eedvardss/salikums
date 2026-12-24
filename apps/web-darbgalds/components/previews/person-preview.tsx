"use client";
import Link from "next/link";
import type { PersonOverview } from "@shared/lib/types";
import {
  professionalIdLabel,
  professionalKinds,
  type ProfessionalOverview,
} from "@shared/lib/professional";
import { companyShortName } from "@shared/lib/company-title";
import { date, number, plural } from "@shared/lib/format";
import Facts from "../facts";
import { roleLabel } from "@shared/components/people";
import Preview, { PreviewNote } from "./preview";
import SideSection from "../workbench/side-section";
import { usePreviewData } from "./use-preview-data";

const COMPANIES = 6;

/** The marked person's companies and roles. */
export function PersonPreview({
  reference,
  href,
}: {
  reference: string;
  /** The person's page, with the way back to this search. */
  href: string;
}) {
  const { data, current, failed } = usePreviewData<PersonOverview>(
    `/api/v1/people/${encodeURIComponent(reference)}?limit=${COMPANIES}`,
  );
  if (failed) return <Failed />;
  if (!data) return <PreviewNote>Ielādē…</PreviewNote>;
  const more = data.company_count - data.associations.length;
  return (
    <Preview
      title={data.name}
      loading={!current}
      note={
        <p>
          {number(data.company_count)}{" "}
          {plural(data.company_count, "uzņēmums", "uzņēmumi")},{" "}
          {number(data.active_company_count)}{" "}
          {plural(data.active_company_count, "aktīvs", "aktīvi")}
        </p>
      }
      open={{ href, label: "Atvērt pārskatu" }}
    >
      <SideSection title="Uzņēmumi un lomas">
        <ul>
          {data.associations.map(({ company, roles }) => (
            <li key={company.registration_number}>
              <Link href={`/company/${company.registration_number}`}>
                {companyShortName(company.name)}
              </Link>
              <small>
                {[...new Set(roles.map(roleLabel))].join(" · ")}
                {company.status !== "active" && " · Uzņēmums neaktīvs"}
              </small>
            </li>
          ))}
        </ul>
        {more > 0 && <p>un vēl {number(more)} pārskatā</p>}
      </SideSection>
    </Preview>
  );
}

/** The marked professional-register entry. */
export function ProfessionalPreview({
  reference,
  href,
}: {
  reference: string;
  href: string;
}) {
  const { data, current, failed } = usePreviewData<ProfessionalOverview>(
    `/api/v1/professionals/${encodeURIComponent(reference)}?limit=5`,
  );
  if (failed) return <Failed />;
  if (!data) return <PreviewNote>Ielādē…</PreviewNote>;
  const { profile, credentials, affiliations } = data;
  return (
    <Preview
      title={profile.name}
      loading={!current}
      note={<p>{professionalKinds[profile.kind]}</p>}
      open={{ href, label: "Atvērt pārskatu" }}
    >
      <Facts
        facts={[
          [professionalIdLabel(profile.kind), profile.source_id],
          ["Statuss", profile.status],
          ["Izsniegts", profile.issued_on && date(profile.issued_on)],
          [
            "Joma",
            [...new Set(credentials.items.map((item) => item.scope))]
              .filter(Boolean)
              .join("; "),
          ],
          [
            "Darbavieta",
            [...new Set(affiliations.items.map((item) => item.employer_name))]
              .filter(Boolean)
              .join("; "),
          ],
        ]}
      />
    </Preview>
  );
}

const Failed = () => (
  <PreviewNote>Priekšskatījumu neizdevās ielādēt.</PreviewNote>
);
