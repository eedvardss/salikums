"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import ScrollResults from "./scroll-results";
import { ArrowUpRight } from "lucide-react";
import type { PersonGroup } from "@/lib/types";
import { date, money, number } from "@/lib/format";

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
    if (role.ownership_percent != null)
      details.push(`${number(role.ownership_percent, 4)} % pamatkapitāla`);
    if (role.votes != null) details.push(`${number(role.votes)} balsis`);
    if (role.shares != null) {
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
      role.nominal_value != null &&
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

export default function People({ groups }: { groups: PersonGroup[] }) {
  const [shown, setShown] = useState(10);
  useEffect(() => setShown(10), [groups]);
  if (!groups?.length)
    return <p className="empty-inline">Šajā datu kopijā nav ierakstu.</p>;
  return (
    <ScrollResults
      label="Cilvēki un īpašnieki"
      hasMore={shown < groups.length}
      onLoadMore={() => setShown((value) => value + 10)}
    >
      <ul className="people-overview">
        {groups.slice(0, shown).map((person) => (
          <li className="people-entry" key={person.id}>
            <h3>
              {person.registration_number &&
              /^\d{11}$/.test(person.registration_number) ? (
                <Link href={`/company/${person.registration_number}`}>
                  {person.name}
                  <ArrowUpRight size={13} />
                </Link>
              ) : person.person_ref ? (
                <Link href={`/person/${encodeURIComponent(person.person_ref)}`}>
                  {person.name}
                  <ArrowUpRight size={13} />
                </Link>
              ) : (
                person.name
              )}
            </h3>
            <ul className="people-roles">
              {person.roles.map((role, index) => (
                <li key={`${role.source_kind}:${role.id}:${index}`}>
                  <span className="people-role-name">{roleLabel(role)}</span>
                  <span className="people-role-detail">
                    {roleDetails(role)}
                  </span>
                  <span
                    className="people-role-date"
                    title={roleDateTitle(role)}
                  >
                    {roleDate(role)}
                  </span>
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
    </ScrollResults>
  );
}
