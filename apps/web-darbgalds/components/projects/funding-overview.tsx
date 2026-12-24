"use client";
import { number, plural } from "@shared/lib/format";
import { percent } from "@shared/lib/procurement";
import { eurShort } from "@shared/lib/procurement-extras";
import { useFetched } from "@design/company-tab-ui";
import Facts, { type Fact } from "../facts";
import Figures from "../figures";
import RankingList from "../ranking-list";
import PaneHeader from "../workbench/pane-header";
import { PaneBody, PaneEmpty } from "../workbench/pane-parts";
import { ProjectSections } from "../workbench/section-links";
import SideSection from "../workbench/side-section";
import Workbench from "../workbench/workbench";
import styles from "./funding-overview.module.css";

export type FundingOverviewData = {
  available: boolean;
  eu_funding: number;
  programs: {
    program: string;
    label: string;
    projects: number;
    finished: number;
    eu_funding: number;
    total_cost: number;
    payments: number;
    with_payments: number;
    funds: { fund: string; projects: number; eu_funding: number }[];
  }[];
  years: {
    year: number;
    projects: number;
    eu_funding: number;
    programs?: Record<string, number>;
  }[];
  recipients: {
    registration_number: string;
    name: string;
    projects: number;
    eu_funding: number;
    share: number | null;
  }[];
  note: string;
};

type Programme = FundingOverviewData["programs"][number];
type AgreementYear = FundingOverviewData["years"][number];
type Recipient = FundingOverviewData["recipients"][number];
const programColour: Record<string, string> = {
  "1420": "var(--chart-1)",
  "2127": "var(--chart-2)",
  af: "var(--chart-3)",
};
const colourOf = (program: string) =>
  programColour[program] || "var(--chart-4)";

/** EU funding at a glance: programme split, agreement years and the largest recipients. */
export default function FundingOverview() {
  const { data, error, retry } = useFetched<FundingOverviewData>(
    "/api/v1/funding/overview",
    "Projektu pārskatu neizdevās ielādēt.",
  );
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
  const projects = programs.reduce((sum, { projects }) => sum + projects, 0);
  const finished = programs.reduce((sum, { finished }) => sum + finished, 0);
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
function ProgrammeFacts({ program }: { program: Programme }) {
  return (
    <section>
      <h3
        className={styles.key}
        style={{ ["--key" as string]: colourOf(program.program) }}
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

function AgreementYears({
  years,
  programs,
}: {
  years: AgreementYear[];
  programs: Programme[];
}) {
  const peak = Math.max(...years.map((year) => year.eu_funding), 1);
  return (
    <figure className={styles.years}>
      <ul className={styles.legend}>
        {programs.map(({ program, label }) => (
          <li
            key={program}
            className={styles.key}
            style={{ ["--key" as string]: colourOf(program) }}
          >
            {label}
          </li>
        ))}
      </ul>
      <div className={styles.bars}>
        {years.map((year) => (
          <YearBar
            key={year.year}
            year={year}
            programs={programs}
            peak={peak}
          />
        ))}
      </div>
      <div className={styles.axis} aria-hidden="true">
        {years.map(({ year }) => (
          <span key={year}>
            {year === years[0].year || year % 5 === 0
              ? year
              : `’${String(year).slice(2)}`}
          </span>
        ))}
      </div>
    </figure>
  );
}

/** One year's funding, stacked by programme when the split is known. */
function YearBar({
  year,
  programs,
  peak,
}: {
  year: AgreementYear;
  programs: Programme[];
  /** Funding of the largest year, drawn at full height. */
  peak: number;
}) {
  const parts = programs
    .map(({ program }) => [program, year.programs?.[program] || 0] as const)
    .filter(([, value]) => value > 0);
  return (
    <div
      className={styles.bar}
      tabIndex={0}
      aria-label={`${year.year}: ${eurShort(year.eu_funding)}, ${number(year.projects)} ${plural(year.projects, "projekts", "projekti")}`}
      style={{
        ["--h" as string]: `${(year.eu_funding / peak) * 100}%`,
      }}
    >
      {(parts.length ? parts : [["", year.eu_funding] as const]).map(
        ([program, value]) => (
          <i
            key={program || "all"}
            style={{
              height: `${(value / peak) * 100}%`,
              background: colourOf(program),
            }}
          />
        ),
      )}
      <b>
        {year.year}: {eurShort(year.eu_funding)} · {number(year.projects)}{" "}
        {plural(year.projects, "projekts", "projekti")}
      </b>
    </div>
  );
}

function LargestRecipients({ recipients }: { recipients: Recipient[] }) {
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
