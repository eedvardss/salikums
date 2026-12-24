import Link from "next/link";
import type { PersonOverview } from "@shared/lib/types";
import { date } from "@shared/lib/format";
import styles from "./person-companies.module.css";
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
    <ul>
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
    <li className={styles.company}>
      <div className={styles.heading}>
        <h3>
          <Link href={`/company/${company.registration_number}`}>
            {company.name}
          </Link>
        </h3>
        <p>
          {!active && <span className={styles.inactive}>Neaktīvs · </span>}
          {company.registration_number}
        </p>
      </div>
      <ul className={styles.roles}>
        {roles.map((role) => (
          <li key={`${role.source_kind}:${role.id}`}>
            <span>{roleLabel(role)}</span>
            <span>{roleDetails(role)}</span>
            <span title={roleDateTitle(role)}>{roleDate(role)}</span>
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
    <details className={styles.history}>
      <summary>Uzņēmuma vēsture</summary>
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
      <Link href={`/company/${company}`} className="text-action">
        Uzņēmuma dati un avoti
      </Link>
    </details>
  );
}
