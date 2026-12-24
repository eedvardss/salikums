import { date, number } from "./format.ts";
import type { PersonOverview } from "./types.ts";

type CompanyHistory = NonNullable<
  PersonOverview["associations"][number]["history"]
>;

/** The people search, with the query the reader came from. */
export const peopleSearchHref = (query: string) =>
  query ? `/people?q=${encodeURIComponent(query)}` : "/people";

/** The first companies by name, then " · +4" for those not listed. */
export function companyNames(companies: { name: string }[], total: number) {
  const hidden = total - companies.length;
  const names = companies.map((company) => company.name).join(" · ");
  return hidden > 0 ? `${names} · +${hidden}` : names;
}

/** " (visi aktīvi)" when all of them are, otherwise how many are. */
export function activeCountText({
  company_count: total,
  active_company_count: active,
}: Pick<PersonOverview, "company_count" | "active_company_count">) {
  if (active === total) return total > 1 ? " (visi aktīvi)" : " (aktīvs)";
  return ` · ${number(active)} aktīvi`;
}

/** Former names, then reorganisations; null when the register has neither. */
export function companyHistory(history: CompanyHistory | null | undefined) {
  if (
    !history ||
    !(history.former_name_count > 0 || history.reorganization_count > 0)
  )
    return null;
  return {
    records: [
      ...history.former_names.map((item) => ({
        key: `${item.name}:${item.until}`,
        title: item.name,
        note: item.until
          ? `Nosaukums līdz ${date(item.until)}`
          : "Iepriekšējais nosaukums",
      })),
      ...history.reorganizations.map((item) => ({
        key: `${item.source_company_number}:${item.target_company_number}:${item.registered_on}:${item.type}`,
        title: `${item.type || "Reorganizācija"} · ${item.source_company_number} → ${item.target_company_number}`,
        note: item.registered_on
          ? `Reģistrēts ${date(item.registered_on)}`
          : "",
      })),
    ],
    /** The register has more records than the overview lists. */
    truncated:
      history.former_name_count > history.former_names.length ||
      history.reorganization_count > history.reorganizations.length,
  };
}

/** How the person's roles in several companies were tied together. */
export const roleMatchText = (method: PersonOverview["match_method"]) =>
  method === "name_mask"
    ? "Lomas sasaistītas pēc vārda un papildu avota datiem."
    : "Šim ierakstam nepietiek datu citu lomu drošai sasaistīšanai.";

export const professionalMatchText =
  "Sakritība pēc vārda un uzņēmuma; personas identitāte nav apstiprināta.";

const sourceTitles: Record<string, string> = {
  officers: "Amatpersonas",
  members: "Dalībnieki",
  stockholders: "Akcionāri",
  beneficial_owners: "Patiesie labuma guvēji",
  register_name_history: "Uzņēmumu nosaukumu vēsture",
  reorganizations: "Reorganizācijas",
  equity_capitals: "Pamatkapitāls",
};
/** Link text for a register the person's page draws on. */
export const personSourceTitle = (name: string) =>
  sourceTitles[name] ?? "Uzņēmumu reģistra dati";
