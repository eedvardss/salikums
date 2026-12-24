import Link from "next/link";
import { money } from "@shared/lib/format";
import {
  roleLabels,
  sourceEntityName,
  type FundingResults,
} from "@shared/lib/funding";
import { LedgerRow, RowValue } from "../ledger/ledger";
import SourceEntity from "@shared/components/source-entity";

/** One EU-funded project: its recipient, programme and EU money. */
export default function ProjectRow({
  project,
  matched,
  rowProps,
}: {
  project: FundingResults["items"][number];
  /** The company or organisation the search found; its role is shown. */
  matched: FundingResults["matched_company" | "matched_source_entity"];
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
          {matched && !!project.roles?.length && (
            <span>
              {"identifier" in matched
                ? sourceEntityName(matched)
                : matched.name}
              : {roleLabels(project.roles)}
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
