import Link from "next/link";
import { ArrowUpRight, ChevronDown } from "lucide-react";
import type { PersonOverview } from "@shared/lib/types";
import { date } from "@shared/lib/format";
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
      {history && (
        <CompanyHistory
          company={company.registration_number}
          history={history}
        />
      )}
    </li>
  );
}

/** Former names and reorganisations; nothing when the register has neither. */
function CompanyHistory({
  company,
  history,
}: {
  company: string;
  history: NonNullable<Association["history"]>;
}) {
  if (!(history.former_name_count > 0 || history.reorganization_count > 0))
    return null;
  const truncated =
    history.former_name_count > history.former_names.length ||
    history.reorganization_count > history.reorganizations.length;
  return (
    <details className="person-company-history">
      <summary>
        Uzņēmuma vēsture <ChevronDown size={13} />
      </summary>
      <ul>
        {history.former_names.map((item) => (
          <li key={`${item.name}:${item.until}`}>
            <span>{item.name}</span>
            <small>
              {item.until
                ? `Nosaukums līdz ${date(item.until)}`
                : "Iepriekšējais nosaukums"}
            </small>
          </li>
        ))}
        {history.reorganizations.map((item) => (
          <li
            key={`${item.source_company_number}:${item.target_company_number}:${item.registered_on}:${item.type}`}
          >
            <span>
              {item.type || "Reorganizācija"} · {item.source_company_number} →{" "}
              {item.target_company_number}
            </span>
            <small>
              {item.registered_on
                ? `Reģistrēts ${date(item.registered_on)}`
                : ""}
            </small>
          </li>
        ))}
      </ul>
      {truncated && (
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
