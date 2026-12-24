"use client";
import { number, plural } from "@shared/lib/format";
import { percent } from "@shared/lib/procurement";
import { eurShort } from "@shared/lib/procurement-extras";
import chart from "@design/agreement-years.module.css";
import { programmeColour } from "@design/programme-colours";
import AgreementYears from "@shared/components/projects/agreement-years";
import { useFundingOverview } from "@shared/components/projects/use-funding-overview";
import {
  type FundingOverviewData,
  type FundingProgramme,
  type FundingRecipient,
  projectTotals,
} from "@shared/lib/funding-overview";
import Facts, { type Fact } from "../facts";
import Figures from "../figures";
import RankingList from "../ranking-list";
import PaneHeader from "../workbench/pane-header";
import { PaneBody, PaneEmpty } from "../workbench/pane-parts";
import { ProjectSections } from "../workbench/section-links";
import SideSection from "../workbench/side-section";
import Workbench from "../workbench/workbench";
import styles from "./funding-overview.module.css";

/** EU funding at a glance: programme split, agreement years and the largest recipients. */
export default function FundingOverview() {
  const { data, error, retry } = useFundingOverview();
  return (
    <Workbench
      railLabel="Sadaļas"
      workLabel="Kopskats"
      sideLabel="Saņēmēji"
      rail={<ProjectSections current="overview" />}
      side={
        data?.available &&
        data.recipients.length > 0 && (
          <LargestRecipients recipients={data.recipients} />
        )
      }
    >
      <PaneHeader
        title="Finansējuma kopskats"
        meta={!data && !error && "Ielādē kopskatu…"}
      />
      {(error || (data && !data.available)) && (
        <PaneEmpty
          failed={!!error}
          title="Kopskats nav pieejams"
          actions={
            error && (
              <button type="button" className="button" onClick={retry}>
                Mēģināt vēlreiz
              </button>
            )
          }
        >
          {error || "Finansējuma dati vēl nav importēti."}
        </PaneEmpty>
      )}
      {data?.available && <Overview data={data} />}
    </Workbench>
  );
}

function Overview({ data }: { data: FundingOverviewData }) {
  const { programs, years } = data;
  const { projects, finished } = projectTotals(programs);
  return (
    <>
      <Figures
        figures={[
          { label: "ES finansējums", value: eurShort(data.eu_funding) },
          { label: "Projekti", value: number(projects) },
          { label: "Pabeigti", value: number(finished) },
        ]}
      />
      <PaneHeader level={2} title="Pa programmām" />
      <div className={styles.programmes}>
        {programs.map((program) => (
          <ProgrammeFacts key={program.program} program={program} />
        ))}
      </div>
      <PaneHeader
        level={2}
        title="Pēc līguma gada"
        meta="ES finansējums projektiem, kuru līgums parakstīts attiecīgajā gadā"
      />
      <PaneBody>
        <AgreementYears years={years} programs={programs} />
      </PaneBody>
      <details className="data-note">
        <summary>Kā aprēķināts</summary>
        <p>{data.note}</p>
      </details>
    </>
  );
}

/** One programme's money, projects and the funds that pay for it. */
function ProgrammeFacts({ program }: { program: FundingProgramme }) {
  return (
    <section>
      <h3
        className={chart.key}
        style={{ ["--key" as string]: programmeColour(program.program) }}
      >
        {program.label}
      </h3>
      <Facts
        facts={[
          ["ES finansējums", eurShort(program.eu_funding)],
          ["Kopējās izmaksas", eurShort(program.total_cost)],
          [
            "Publicētie maksājumi",
            `${eurShort(program.payments)} (${number(program.with_payments)} no ${number(program.projects)} projektiem)`,
          ],
          [
            "Projekti",
            `${number(program.projects)}, pabeigti ${number(program.finished)}`,
          ],
          ...(program.funds.length > 1
            ? program.funds.map(({ fund, eu_funding }): Fact => [
                fund,
                eurShort(eu_funding),
              ])
            : []),
        ]}
      />
    </section>
  );
}

function LargestRecipients({ recipients }: { recipients: FundingRecipient[] }) {
  return (
    <SideSection title="Lielākie saņēmēji">
      <p>ES finansējums kopā un daļa no visa; uzņēmumi UR kopijā</p>
      <RankingList
        rows={recipients.slice(0, 10).map((recipient) => ({
          key: recipient.registration_number,
          name: recipient.name,
          href: `/company/${recipient.registration_number}?section=funding#details`,
          detail: `${number(recipient.projects)} ${plural(recipient.projects, "projekts", "projekti")}`,
          amount: recipient.eu_funding,
          figure: eurShort(recipient.eu_funding),
          share: recipient.share !== null ? percent(recipient.share) : null,
        }))}
      />
    </SideSection>
  );
}
