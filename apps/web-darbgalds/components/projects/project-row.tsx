import Link from "next/link";
import { money } from "@shared/lib/format";
import type { FundingProject, matchedRoles } from "@shared/lib/funding";
import { LedgerRow, RowValue } from "../ledger/ledger";
import SourceEntity from "@shared/components/source-entity";

/** One EU-funded project: its recipient, programme and EU money. */
export default function ProjectRow({
  project,
  matched,
  rowProps,
}: {
  project: FundingProject;
  /** The part of the company or organisation the search found. */
  matched: ReturnType<typeof matchedRoles>;
  rowProps: object;
}) {
  return (
    <LedgerRow
      title={project.name}
      href={`/projects/${project.id}`}
      meta={
        <>
          {project.recipient ? (
            <Link href={`/company/${project.recipient.registration_number}`}>
              {project.recipient.name}
            </Link>
          ) : (
            project.recipient_source && (
              <SourceEntity entity={project.recipient_source} />
            )
          )}
          {matched && (
            <span>
              {matched.name}: {matched.roles}
            </span>
          )}
          <span>{project.program_label}</span>
          {project.status && <span>{project.status}</span>}
        </>
      }
      value={
        <RowValue note="ES finansējums">
          {project.eu_funding == null ? null : money(project.eu_funding, "EUR")}
        </RowValue>
      }
      rowProps={rowProps}
    />
  );
}
