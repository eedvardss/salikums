"use client";

import Link from "next/link";
import { number, plural } from "@shared/lib/format";
import { percent } from "@shared/lib/procurement";
import { eurShort } from "@shared/lib/procurement-extras";
import charts from "./charts.module.css";
import { sectionStyles as s } from "./section-ui";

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
type ProgrammeColours = { background: string; text: string };

// One green per programme, darkest for the oldest; the lightest takes dark text.
const coloursByProgram: Record<string, ProgrammeColours> = {
  "1420": { background: "#246b57", text: "#fff" },
  "2127": { background: "#4f9a83", text: "#fff" },
  af: { background: "#a9cfc1", text: "#1d1d1f" },
};
const otherProgramme = { background: "#c9c4b9", text: "#1d1d1f" };
const programColours = (program: string) =>
  coloursByProgram[program] || otherProgramme;

const fundColours = ["#302f29", "#7a766c", "#b3ada0", "#d8d3c8"];
const fundColour = (index: number) => fundColours[index] || fundColours[3];

/** EU funding at a glance: programme split, agreement years and the largest recipients. */
export default function FundingOverview({
  data,
}: {
  data: FundingOverviewData;
}) {
  const { programs, years, recipients } = data;
  const projects = programs.reduce((sum, { projects }) => sum + projects, 0);
  const finished = programs.reduce((sum, { finished }) => sum + finished, 0);
  return (
    <section aria-labelledby="funding-overview-title">
      <h2 id="funding-overview-title" className={s.summary}>
        {eurShort(data.eu_funding)} ES finansējuma {number(projects)}{" "}
        {plural(projects, "projektā", "projektos")}.{" "}
        <span>
          {number(finished)} {plural(finished, "ir pabeigts", "ir pabeigti")}.
        </span>
      </h2>
      <div className={charts.split} aria-label="ES finansējums pa programmām">
        {programs.map((program) => (
          <ProgrammeSplit key={program.program} program={program} />
        ))}
      </div>
      <div className={charts.pair}>
        <AgreementYears years={years} programs={programs} />
        {recipients.length > 0 && <LargestRecipients recipients={recipients} />}
      </div>
      <details className={s.sources}>
        <summary>Kā aprēķināts</summary>
        <p>{data.note}</p>
      </details>
    </section>
  );
}

/** One programme's bar, as wide as its share of the funding, and its facts. */
function ProgrammeSplit({ program }: { program: Programme }) {
  const colours = programColours(program.program);
  return (
    <div style={{ flex: `${program.eu_funding} 1 0` }}>
      <div
        className={charts.splitBar}
        style={{
          ["--k" as string]: colours.background,
          ["--fg" as string]: colours.text,
        }}
      >
        <b>{eurShort(program.eu_funding)}</b>
        <span>{program.label}</span>
      </div>
      <dl className={charts.splitFacts}>
        <div>
          <dd>
            {number(program.projects)}{" "}
            {plural(program.projects, "projekts", "projekti")}
          </dd>
          <dt> · pabeigti </dt>
          <dd>{number(program.finished)}</dd>
        </div>
        <div>
          <dt>Kopējās izmaksas </dt>
          <dd>{eurShort(program.total_cost)}</dd>
        </div>
        <div>
          <dt>Publicētie maksājumi </dt>
          <dd>{eurShort(program.payments)}</dd>
          <dt>
            {" "}
            · {number(program.with_payments)} no {number(program.projects)}
          </dt>
        </div>
      </dl>
      {program.funds.length > 1 && (
        <FundMix funds={program.funds} total={program.eu_funding} />
      )}
    </div>
  );
}

/** How much of a programme each EU fund pays for. */
function FundMix({
  funds,
  total,
}: {
  funds: Programme["funds"];
  total: number;
}) {
  return (
    <>
      <div className={charts.fundMix} aria-hidden="true">
        {funds.map((fund, index) => (
          <i
            key={fund.fund}
            style={{
              width: `${(fund.eu_funding / Math.max(total, 1)) * 100}%`,
              background: fundColour(index),
            }}
          />
        ))}
      </div>
      <ul className={charts.legend}>
        {funds.map((fund, index) => (
          <li
            key={fund.fund}
            style={{
              ["--k" as string]: fundColour(index),
            }}
          >
            {fund.fund} {eurShort(fund.eu_funding)}
          </li>
        ))}
      </ul>
    </>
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
    <figure className={`${charts.block} ${charts.yearChart}`}>
      <h2>Pēc līguma gada</h2>
      <p>ES finansējums projektiem, kuru līgums parakstīts attiecīgajā gadā</p>
      <ul className={charts.legend}>
        {programs.map((program) => (
          <li
            key={program.program}
            style={{
              ["--k" as string]: programColours(program.program).background,
            }}
          >
            {program.label}
          </li>
        ))}
      </ul>
      <div className={charts.yearBars}>
        {years.map((year) => (
          <YearBar
            key={year.year}
            year={year}
            programs={programs}
            peak={peak}
          />
        ))}
      </div>
      <div className={charts.yearAxis} aria-hidden="true">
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
      className={charts.yearBar}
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
              background: programColours(program).background,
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
  const largest = Math.max(...recipients.map((r) => r.eu_funding), 1);
  return (
    <section className={charts.block}>
      <h2>Lielākie saņēmēji</h2>
      <p>ES finansējums kopā un daļa no visa · uzņēmumi UR kopijā</p>
      <ol className={charts.rank}>
        {recipients.slice(0, 10).map((recipient) => (
          <li key={recipient.registration_number}>
            <span className={charts.name}>
              <Link
                href={`/company/${recipient.registration_number}?section=funding#details`}
              >
                {recipient.name}
              </Link>
              <small>
                {number(recipient.projects)}{" "}
                {plural(recipient.projects, "projekts", "projekti")}
              </small>
            </span>
            <span className={charts.figure}>
              {eurShort(recipient.eu_funding)}
              {recipient.share !== null && (
                <small>{percent(recipient.share)}</small>
              )}
            </span>
            <span className={charts.share} aria-hidden="true">
              <i
                style={{
                  width: `${(recipient.eu_funding / largest) * 100}%`,
                }}
              />
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}
