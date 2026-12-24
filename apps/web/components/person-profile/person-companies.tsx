import Link from "next/link";
import { ArrowUpRight, ChevronDown } from "lucide-react";
import type { PersonOverview } from "@shared/lib/types";
import { companyHistory } from "@shared/lib/person";
import {
  roleDate,
  roleDateTitle,
  roleDetails,
  roleLabel,
} from "@shared/components/people";

type Association = PersonOverview["associations"][number];

/** Every company the person has a role in, with the roles and its past names. */
export function PersonCompanies({
  associations,
}: {
  associations: Association[];
}) {
  return (
    <ul className="person-company-list">
      {associations.map((entry) => (
        <CompanyRoles key={entry.company.registration_number} entry={entry} />
      ))}
    </ul>
  );
}

function CompanyRoles({ entry }: { entry: Association }) {
  const { company, roles, history } = entry;
  const active = company.status === "active";
  return (
    <li>
      <div className="person-company-heading">
        <h3>
          <Link href={`/company/${company.registration_number}`}>
            {company.name}
            <ArrowUpRight size={14} />
          </Link>
        </h3>
        <div className="person-company-meta">
          <span className={`status ${active ? "active" : "inactive"}`}>
            <i />
            {active ? "Aktīvs" : "Neaktīvs"}
          </span>
          <span>{company.registration_number}</span>
        </div>
      </div>
      <ul className="people-roles person-company-roles">
        {roles.map((role) => (
          <li key={`${role.source_kind}:${role.id}`}>
            <span className="people-role-name">{roleLabel(role)}</span>
            <span className="people-role-detail">{roleDetails(role)}</span>
            <span className="people-role-date" title={roleDateTitle(role)}>
              {roleDate(role)}
            </span>
          </li>
        ))}
      </ul>
      <CompanyHistory company={company.registration_number} history={history} />
    </li>
  );
}

/** Former names and reorganisations; nothing when the register has neither. */
function CompanyHistory({
  company,
  history,
}: {
  company: string;
  history: Association["history"];
}) {
  const shown = companyHistory(history);
  if (!shown) return null;
  return (
    <details className="person-company-history">
      <summary>
        Uzņēmuma vēsture <ChevronDown size={13} />
      </summary>
      <ul>
        {shown.records.map(({ key, title, note }) => (
          <li key={key}>
            <span>{title}</span>
            <small>{note}</small>
          </li>
        ))}
      </ul>
      {shown.truncated && (
        <p>
          Pārskatā redzami jaunākie vēstures ieraksti. Visi ieraksti — uzņēmuma
          datos.
        </p>
      )}
      <Link href={`/company/${company}`}>
        Uzņēmuma dati un avoti <ArrowUpRight size={12} />
      </Link>
    </details>
  );
}
