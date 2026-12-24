import Link from "next/link";
import { ArrowUpRight, Building2, UserRound } from "lucide-react";
import type { PersonOverview } from "@shared/lib/types";
import { number } from "@shared/lib/format";
import { companyShortName } from "@shared/lib/company-title";

const MAX_COMPANIES = 8;
const ROW_HEIGHT = 64;

/** The person on the left, joined by curves to their first companies on the right. */
export function PersonNetwork({ data }: { data: PersonOverview }) {
  const companies = data.associations.slice(0, MAX_COMPANIES);
  const height = Math.max(220, companies.length * ROW_HEIGHT + 32);
  return (
    <>
      <div className="person-network" style={{ height }}>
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
              stroke="#cdd9d1"
              strokeWidth="1.3"
            />
          ))}
        </svg>
        <div className="person-network-root">
          <span>
            <UserRound size={23} />
          </span>
          <strong>{data.name}</strong>
        </div>
        {companies.map((entry, i) => (
          <Link
            className="person-network-company"
            key={entry.company.registration_number}
            href={`/company/${entry.company.registration_number}`}
            style={{ top: i * ROW_HEIGHT + 28 }}
            title={entry.company.name}
          >
            <Building2 size={18} />
            <span>{companyShortName(entry.company.name)}</span>
            <ArrowUpRight size={12} />
          </Link>
        ))}
      </div>
      {data.company_count > companies.length && (
        <p className="network-limit">
          Grafikā {number(companies.length)} no {number(data.company_count)}{" "}
          uzņēmumiem. Pārējie pieejami uzņēmumu sarakstā.
        </p>
      )}
    </>
  );
}
