"use client";

import Link from "next/link";
import { number, plural } from "@shared/lib/format";
import { percent } from "@shared/lib/procurement";
import { eurShort } from "@shared/lib/procurement-extras";
import chart from "@design/agreement-years.module.css";
import {
  programmeColour,
  programmeTextColour,
} from "@design/programme-colours";
import AgreementYears from "@shared/components/projects/agreement-years";
import {
  type FundingOverviewData,
  type FundingProgramme,
  type FundingRecipient,
  projectTotals,
} from "@shared/lib/funding-overview";
import charts from "./charts.module.css";
import { sectionStyles as s } from "./section-ui";

const fundColours = ["#302f29", "#7a766c", "#b3ada0", "#d8d3c8"];
const fundColour = (index: number) => fundColours[index] || fundColours[3];

/** EU funding at a glance: programme split, agreement years and the largest recipients. */
export default function FundingOverview({
  data,
}: {
  data: FundingOverviewData;
}) {
  const { programs, years, recipients } = data;
  const { projects, finished } = projectTotals(programs);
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
        <section className={charts.block}>
          <h2>Pēc līguma gada</h2>
          <p>
            ES finansējums projektiem, kuru līgums parakstīts attiecīgajā gadā
          </p>
          <AgreementYears years={years} programs={programs} />
        </section>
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
function ProgrammeSplit({ program }: { program: FundingProgramme }) {
  return (
    <div style={{ flex: `${program.eu_funding} 1 0` }}>
      <div
        className={charts.splitBar}
        style={{
          ["--k" as string]: programmeColour(program.program),
          ["--fg" as string]: programmeTextColour(program.program),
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
  funds: FundingProgramme["funds"];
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
      <ul className={chart.legend}>
        {funds.map((fund, index) => (
          <li
            key={fund.fund}
            className={chart.key}
            style={{ ["--key" as string]: fundColour(index) }}
          >
            {fund.fund} {eurShort(fund.eu_funding)}
          </li>
        ))}
      </ul>
    </>
  );
}

function LargestRecipients({ recipients }: { recipients: FundingRecipient[] }) {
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
