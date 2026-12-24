"use client";
import { useState } from "react";
import { date, money, number } from "@shared/lib/format";
import type { FundingDetail } from "@shared/lib/funding";
import type { MoneyTrail } from "@shared/lib/public-money";
import Facts from "../facts";
import Figures from "../figures";
import { useGrowingList } from "@shared/components/use-growing-list";
import PaneHeader from "../workbench/pane-header";
import { PaneNote } from "../workbench/pane-parts";
import { RailSections } from "../workbench/rail";
import RecordHeader from "../workbench/record-header";
import { ProjectSections } from "../workbench/section-links";
import SideSection from "../workbench/side-section";
import Workbench from "../workbench/workbench";
import Participants from "./participants";
import ProjectIndicators from "./project-indicators";
import ProjectRecords from "./project-records";
import {
  useProjectRecords,
  type RecordsTab,
} from "@shared/components/projects/use-project-records";

const sectionTitles = {
  overview: "Pārskats",
  payments: "Maksājumi",
  contracts: "Līgumu ieraksti",
};
type Section = "overview" | RecordsTab;

/** One EU-funded project: its money, participants, indicators and records. */
export default function ProjectPage({
  initial: project,
}: {
  initial: FundingDetail;
}) {
  const [section, setSection] = useState<Section>("overview");
  const records = useProjectRecords(project);
  const trail = useGrowingList({
    url: `/api/v1/funding/${project.id}/trail`,
    listOf: (trail: MoneyTrail) => trail.participants,
    withList: (trail, participants) => ({ ...trail, participants }),
    itemKey: "registration_number",
    messages: {
      load: "Projekta saistību ierakstus neizdevās ielādēt.",
      loadEmpty: "Projekta saistību ieraksti nav pieejami.",
      loadMore: "Nākamos saistību ierakstus neizdevās ielādēt.",
      loadMoreEmpty: "Nākamie saistību ieraksti nav pieejami.",
    },
  });
  function open(next: Section) {
    setSection(next);
    if (next !== "overview") records.switchTab(next);
  }
  return (
    <Workbench
      railLabel="Sadaļas"
      workLabel={sectionTitles[section]}
      sideLabel="Dati un avoti"
      lead={
        <RecordHeader
          title={project.name}
          back={{ href: "/projects", label: "ES fondu projekti" }}
        >
          <span>{project.number}</span>
          <span>{project.program_label}</span>
          {project.status && <span>{project.status}</span>}
          {(project.start || project.end) && (
            <span>
              {date(project.start)}–{date(project.end)}
            </span>
          )}
        </RecordHeader>
      }
      rail={
        <>
          <RailSections
            title="Projekts"
            value={section}
            onChange={(next) => open(next as Section)}
            options={[
              { value: "overview", label: sectionTitles.overview },
              {
                value: "payments",
                label: sectionTitles.payments,
                count: project.payments.total,
              },
              {
                value: "contracts",
                label: sectionTitles.contracts,
                count: project.contracts.total,
              },
            ]}
          />
          <ProjectSections current={null} />
        </>
      }
      side={<ProjectFacts project={project} trail={trail.data} />}
    >
      {section === "overview" ? (
        <>
          <Amounts project={project} trail={trail.data} />
          {project.description && (
            <>
              <PaneHeader level={2} title="Par projektu" />
              <PaneNote>{project.description}</PaneNote>
            </>
          )}
          <Participants project={project} trail={trail} />
          <ProjectIndicators project={project.id} />
        </>
      ) : (
        <>
          <PaneHeader level={2} title={sectionTitles[section]} />
          <ProjectRecords project={project} records={records} />
        </>
      )}
    </Workbench>
  );
}

function Amounts({
  project,
  trail,
}: {
  project: FundingDetail;
  trail: MoneyTrail | null;
}) {
  return (
    <Figures
      figures={[
        {
          label: "Projekta budžets",
          value: money(project.total_cost, "EUR"),
        },
        {
          label: "ES līdzfinansējums",
          value: money(project.eu_funding, "EUR"),
        },
        {
          label: "Publicētie maksājumi",
          value: money(project.payments_total, "EUR"),
          note: `${number(project.payment_count)} ieraksti${
            trail?.payments.first && trail.payments.last
              ? `, ${date(trail.payments.first)}–${date(trail.payments.last)}`
              : ""
          }`,
        },
      ]}
    />
  );
}

/** Dates and links of the source, and what its figures do not say. */
function ProjectFacts({
  project,
  trail,
}: {
  project: FundingDetail;
  trail: MoneyTrail | null;
}) {
  const links = [
    { href: trail?.sources.project || project.source_url, label: "Projekts" },
    { href: trail?.sources.payments, label: "Maksājumi" },
    { href: trail?.sources.contracts, label: "Līgumi" },
  ];
  return (
    <>
      <SideSection title="Dati">
        <Facts
          facts={[
            ["Fonds", project.fund],
            [
              "Finansējuma līgums",
              trail?.agreement_signed_on && date(trail.agreement_signed_on),
            ],
            ["Atjaunots avotā", project.updated_at && date(project.updated_at)],
            ["Vietējā kopija", date(project.snapshot_at)],
            [
              "CFLA dati",
              <span key="links">
                {links.map(
                  ({ href, label }) =>
                    href && (
                      <span key={label}>
                        <a href={href} target="_blank" rel="noreferrer">
                          {label}
                        </a>{" "}
                      </span>
                    ),
                )}
              </span>,
            ],
          ]}
        />
        {project.source_updated_at && !project.updated_at && (
          <p>
            Avotā norādītais atjaunošanas datums (
            {date(project.source_updated_at)}) ir vēlāks par datu kopiju; tas
            nav izmantots aktualitātes noteikšanai.
          </p>
        )}
      </SideSection>
      <SideSection title="Kā lasīt summas">
        <p>
          Summas attiecas uz projektu, nevis katru iesaistīto uzņēmumu.
          Maksājumi publicēti projektam; saņemtā summa katram izpildītājam nav
          identificēta. Līgumu ieraksti netiek summēti ar projekta maksājumiem.
        </p>
        <p>
          Saņēmēji, partneri un izpildītāji sasaistīti tikai pēc avota
          reģistrācijas numura. Puses bez reģistrācijas numura un fiziskas
          personas netiek rādītas.
        </p>
      </SideSection>
    </>
  );
}
