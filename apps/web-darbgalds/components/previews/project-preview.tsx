"use client";
import Link from "next/link";
import type { FundingDetail } from "@shared/lib/funding";
import { roleLabels, unlinkedParticipants } from "@shared/lib/funding";
import { companiesWithRoles } from "@shared/lib/public-money";
import { date, money, number } from "@shared/lib/format";
import Facts from "../facts";
import SourceEntity from "@shared/components/source-entity";
import Preview, { PreviewNote } from "./preview";
import SideSection from "../workbench/side-section";
import { usePreviewData } from "./use-preview-data";

const PARTICIPANTS = 6;

/** The marked EU-funded project: money, dates and who takes part. */
export default function ProjectPreview({ id }: { id: string }) {
  const {
    data: project,
    current,
    failed,
  } = usePreviewData<FundingDetail>(`/api/v1/funding/${id}`);
  if (failed)
    return <PreviewNote>Priekšskatījumu neizdevās ielādēt.</PreviewNote>;
  if (!project) return <PreviewNote>Ielādē…</PreviewNote>;
  const companies = companiesWithRoles(project.participants);
  const unlinked = unlinkedParticipants(project)?.items ?? [];
  const hidden = companies.length + unlinked.length - PARTICIPANTS;
  return (
    <Preview
      title={project.name}
      loading={!current}
      open={{ href: `/projects/${project.id}`, label: "Atvērt projektu" }}
    >
      <Facts
        facts={[
          ["ES finansējums", money(project.eu_funding, "EUR")],
          ["Kopējās izmaksas", money(project.total_cost, "EUR")],
          [
            "Maksājumi",
            project.payment_count
              ? `${money(project.payments_total, "EUR")} (${number(project.payment_count)})`
              : null,
          ],
          [
            "Norise",
            project.start || project.end
              ? `${date(project.start)}–${date(project.end)}`
              : null,
          ],
          ["Programma", project.program_label],
          ["Statuss", project.status],
          ["Numurs", project.number],
        ]}
      />
      {companies.length + unlinked.length > 0 && (
        <SideSection title="Iesaistītie">
          <ul>
            {companies.slice(0, PARTICIPANTS).map((company) => (
              <li key={company.registration_number}>
                <Link href={`/company/${company.registration_number}`}>
                  {company.name}
                </Link>
                <small>{roleLabels(company.roles)}</small>
              </li>
            ))}
            {unlinked
              .slice(0, Math.max(0, PARTICIPANTS - companies.length))
              .map((entity) => (
                <li key={entity.identifier}>
                  <SourceEntity entity={entity} />
                  <small>{roleLabels(entity.roles)}</small>
                </li>
              ))}
          </ul>
          {hidden > 0 && <p>un vēl {number(hidden)} projekta lapā</p>}
        </SideSection>
      )}
    </Preview>
  );
}
