import { date } from "../../lib/format";
import type { FundingProject } from "../../lib/funding";

/** Says so when the source names an update date later than our copy of it. */
export default function SourceDateNote({
  project,
}: {
  project: FundingProject;
}) {
  if (!project.source_updated_at || project.updated_at) return null;
  return (
    <p>
      Avotā norādītais atjaunošanas datums ({date(project.source_updated_at)})
      ir vēlāks par datu kopiju; tas nav izmantots aktualitātes noteikšanai.
    </p>
  );
}
