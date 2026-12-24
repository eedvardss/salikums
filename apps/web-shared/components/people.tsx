"use client";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import type { PersonGroup } from "../lib/types";
import { date, money, number } from "../lib/format";
import { More, tab } from "./company-tab-ui";
import { useReveal } from "./use-reveal";
import styles from "@design/people.module.css";

type Role = PersonGroup["roles"][number];
const positions: Record<string, string> = {
  CHAIR_OF_BOARD: "Valdes priekšsēdētājs",
  DEPUTY_CHAIR_OF_BOARD: "Valdes priekšsēdētāja vietnieks",
  MEMBER_OF_BOARD: "Valdes loceklis",
  BOARD_MEMBER: "Valdes loceklis",
  CHAIR_OF_COUNCIL: "Padomes priekšsēdētājs",
  DEPUTY_CHAIR_OF_COUNCIL: "Padomes priekšsēdētāja vietnieks",
  MEMBER_OF_COUNCIL: "Padomes loceklis",
  LIQUIDATOR: "Likvidators",
  PROCURIST: "Prokūrists",
};
export function roleLabel(role: Role) {
  if (role.source_kind === "officers")
    return positions[role.position || ""] || "Amatpersona";
  if (role.source_kind === "stockholders") return "Akcionārs";
  if (role.source_kind === "members") return "Dalībnieks";
  return "Patiesais labuma guvējs";
}
const regions = new Intl.DisplayNames(["lv"], {
  type: "region",
  fallback: "none",
});
function country(code: unknown) {
  return typeof code === "string" && /^[A-Z]{2}$/.test(code)
    ? regions.of(code)
    : undefined;
}
export function roleDate(role: Role) {
  if (role.effective_from) return `Kopš ${date(role.effective_from)}`;
  if (role.registered_on) return `Reģistrēts ${date(role.registered_on)}`;
  return role.since ? `Kopš ${date(role.since)}` : "";
}
export function roleDateTitle(role: Role) {
  return role.effective_from &&
    role.registered_on &&
    role.effective_from !== role.registered_on
    ? `Reģistrēts ${date(role.registered_on)}`
    : undefined;
}
export function roleDetails(role: Role) {
  const details: string[] = [];
  if (role.source_kind === "officers") {
    if (role.representation === "INDIVIDUALLY")
      details.push("Pārstāv atsevišķi");
    if (role.representation === "JOINTLY") {
      const minimum = Number(role.raw?.representation_with_at_least);
      details.push(
        minimum > 0
          ? `Pārstāv kopā ar vismaz ${minimum} amatpersonām`
          : "Pārstāv kopīgi",
      );
    }
  }
  if (["members", "stockholders"].includes(role.source_kind)) {
    // A published zero means the register gives no figure, not a holding of nothing.
    if (role.ownership_percent)
      details.push(`${number(role.ownership_percent, 4)} % pamatkapitāla`);
    if (role.votes) details.push(`${number(role.votes)} balsis`);
    if (role.shares) {
      const singular = role.shares % 10 === 1 && role.shares % 100 !== 11;
      const noun =
        role.source_kind === "stockholders"
          ? singular
            ? "akcija"
            : "akcijas"
          : singular
            ? "daļa"
            : "daļas";
      details.push(`${number(role.shares, 4)} ${noun}`);
    }
    if (
      role.nominal_value &&
      /^(EUR|LVL|USD|GBP|CHF|SEK|NOK|DKK)$/.test(role.currency || "")
    ) {
      details.push(
        `${money(role.nominal_value, role.currency)} nominālvērtība`,
      );
    }
  }
  if (role.source_kind === "beneficial_owners") {
    const nationality = country(role.nationality);
    if (nationality) details.push(`Valstspiederība: ${nationality}`);
    const residence = country(role.raw?.residence);
    if (residence && residence !== nationality)
      details.push(`Dzīvesvietas valsts: ${residence}`);
  }
  return details.join(" · ");
}

/** The register's placeholder for a holder it publishes without a name. */
const unnamedHolder = "Nosaukums nav norādīts";

/** A holder the register gives no name for, e.g. shares kept with a depository. */
const isUnnamed = (person: Pick<PersonGroup, "name">) =>
  person.name === unnamedHolder;

/** The depository that keeps the shares of an unnamed holder, as published. */
function roleDepository(role: Role) {
  const name = role.raw?.depository_name;
  return typeof name === "string" && name ? `Depozitārijs ${name}` : "";
}

/** Company-only mode: one neutral line where the natural persons would be. */
function Withheld({ company }: { company: string }) {
  return (
    <p className={tab.empty}>
      Personu dati šajā versijā netiek publicēti.{" "}
      <a
        className="text-action"
        href={`https://info.ur.gov.lv/#/legal-entity/${company}`}
        target="_blank"
        rel="noreferrer"
      >
        Uzņēmumu reģistrs <ArrowUpRight size={14} />
      </a>
    </p>
  );
}

function Name({ person }: { person: PersonGroup }) {
  if (isUnnamed(person))
    return <>{roleLabel(person.roles[0])} (nosaukums nav publicēts)</>;
  const href =
    person.registration_number && /^\d{11}$/.test(person.registration_number)
      ? `/company/${person.registration_number}`
      : person.person_ref
        ? `/person/${encodeURIComponent(person.person_ref)}`
        : null;
  return href ? (
    <Link href={href}>
      {person.name}
      <ArrowUpRight size={13} aria-hidden="true" />
    </Link>
  ) : (
    <>{person.name}</>
  );
}

export default function People({
  groups,
  withheld = false,
  company,
}: {
  groups: PersonGroup[];
  /** Natural persons are left out of the response (company-only mode). */
  withheld?: boolean;
  company: string;
}) {
  const { count, more } = useReveal(12, 50);
  if (!groups?.length)
    return withheld ? (
      <Withheld company={company} />
    ) : (
      <p className={tab.empty}>Ierakstu nav.</p>
    );
  return (
    <>
      <ul className={styles.people} aria-label="Cilvēki un īpašnieki">
        {groups.slice(0, count).map((person) => {
          const unnamed = isUnnamed(person);
          return (
            <li className={styles.person} key={person.id}>
              <h3 className={styles.name}>
                <Name person={person} />
              </h3>
              <ul className={styles.roles}>
                {person.roles.map((role, index) => {
                  const detail = [
                    roleDetails(role),
                    unnamed && roleDepository(role),
                  ]
                    .filter(Boolean)
                    .join(" · ");
                  return (
                    <li key={`${role.source_kind}:${role.id}:${index}`}>
                      {!unnamed && (
                        <span className={styles.role}>{roleLabel(role)}</span>
                      )}
                      {detail && (
                        <span className={styles.detail}>{detail}</span>
                      )}
                      <span className={styles.date} title={roleDateTitle(role)}>
                        {roleDate(role)}
                      </span>
                    </li>
                  );
                })}
              </ul>
            </li>
          );
        })}
      </ul>
      <More left={groups.length - count} onClick={more} />
      {withheld && <Withheld company={company} />}
    </>
  );
}
