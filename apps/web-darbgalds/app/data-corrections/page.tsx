import CorrectionRequest from "@/components/correction-request";
import PaneHeader from "@/components/workbench/pane-header";
import { PaneBody } from "@/components/workbench/pane-parts";
import { AboutSections } from "@/components/workbench/section-links";
import SideSection from "@/components/workbench/side-section";
import Workbench from "@/components/workbench/workbench";
import { legalSections } from "@shared/components/legal-sections";
import { getLegalDocument, getLegalOperator } from "@shared/lib/legal-content";
import { date } from "@shared/lib/format";

import { companyParam } from "@shared/routes/route-params";

export const dynamic = "force-dynamic";
export { correctionsMetadata as metadata } from "@shared/routes/page-metadata";

/** The request form, with how requests are handled beside it. */
export default async function Page({
  searchParams,
}: {
  searchParams: Promise<{ company?: string | string[] }>;
}) {
  const reference = companyParam((await searchParams).company);
  const { title, description, updatedAt } = getLegalDocument("corrections");
  return (
    <Workbench
      railLabel="Sadaļas"
      workLabel="Pieprasījums"
      sideLabel="Kārtība"
      rail={<AboutSections current="corrections" />}
      side={legalSections("corrections").map(({ id, title, body }) => (
        <SideSection key={id} title={title}>
          {body}
        </SideSection>
      ))}
    >
      <PaneHeader title={title} meta={`Atjaunināts ${date(updatedAt)}`} />
      <PaneBody>
        <CorrectionRequest
          key={reference}
          company={reference}
          email={getLegalOperator().privacyEmail || undefined}
          lead={description}
        />
      </PaneBody>
    </Workbench>
  );
}
