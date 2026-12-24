import CorrectionRequest from "@/components/correction-request";
import { legalSections } from "@/components/legal-document";
import PaneHeader from "@/components/workbench/pane-header";
import { PaneBody } from "@/components/workbench/pane-parts";
import { AboutSections } from "@/components/workbench/section-links";
import SideSection from "@/components/workbench/side-section";
import Workbench from "@/components/workbench/workbench";
import { getLegalDocument, getLegalOperator } from "@shared/lib/legal-content";
import { date } from "@shared/lib/format";

export const dynamic = "force-dynamic";
export const metadata = { title: "Datu labošana" };

/** The request form, with how requests are handled beside it. */
export default async function Page({
  searchParams,
}: {
  searchParams: Promise<{ company?: string }>;
}) {
  const { company } = await searchParams;
  const reference = company && /^[0-9]{11}$/.test(company) ? company : "";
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
