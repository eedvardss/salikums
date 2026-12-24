import { programmeColour } from "@design/programme-colours";
import styles from "@design/agreement-years.module.css";
import { number, plural } from "../../lib/format";
import type {
  AgreementYear,
  FundingProgramme,
} from "../../lib/funding-overview";
import { eurShort } from "../../lib/procurement-extras";

/** EU funding per agreement year, each column stacked by programme. */
export default function AgreementYears({
  years,
  programs,
}: {
  years: AgreementYear[];
  programs: FundingProgramme[];
}) {
  const peak = Math.max(...years.map((year) => year.eu_funding), 1);
  return (
    <figure className={styles.years}>
      <ul className={styles.legend}>
        {programs.map(({ program, label }) => (
          <li
            key={program}
            className={styles.key}
            style={{ ["--key" as string]: programmeColour(program) }}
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
  programs: FundingProgramme[];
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
              background: programmeColour(program),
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
