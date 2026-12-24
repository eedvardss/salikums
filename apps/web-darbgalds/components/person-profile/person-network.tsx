import Link from "next/link";
import type { PersonOverview } from "@shared/lib/types";
import { number } from "@shared/lib/format";
import { companyShortName } from "@shared/lib/company-title";
import { PaneNote } from "../workbench/pane-parts";
import styles from "./person-network.module.css";

const MAX_COMPANIES = 8;
const ROW_HEIGHT = 56;

/** The person on the left, joined by curves to their first companies on the right. */
export function PersonNetwork({ data }: { data: PersonOverview }) {
  const companies = data.associations.slice(0, MAX_COMPANIES);
  const height = Math.max(220, companies.length * ROW_HEIGHT + 32);
  return (
    <>
      <div className={styles.network} style={{ height }}>
        <svg
          viewBox={`0 0 1000 ${height}`}
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          {companies.map((entry, i) => (
            <path
              key={entry.company.registration_number}
              d={`M 210 ${height / 2} C 420 ${height / 2}, 420 ${i * ROW_HEIGHT + 48}, 560 ${i * ROW_HEIGHT + 48}`}
              fill="none"
              stroke="var(--line-strong)"
            />
          ))}
        </svg>
        <strong className={styles.person}>{data.name}</strong>
        {companies.map((entry, i) => (
          <Link
            className={styles.company}
            key={entry.company.registration_number}
            href={`/company/${entry.company.registration_number}`}
            style={{ top: i * ROW_HEIGHT + 28 }}
            title={entry.company.name}
          >
            <span>{companyShortName(entry.company.name)}</span>
          </Link>
        ))}
      </div>
      {data.company_count > companies.length && (
        <PaneNote>
          Grafikā {number(companies.length)} no {number(data.company_count)}{" "}
          uzņēmumiem. Pārējie pieejami uzņēmumu sarakstā.
        </PaneNote>
      )}
    </>
  );
}
