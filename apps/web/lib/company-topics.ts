import type { Profile } from "./types";
import { quarterSection } from "./supplemental";
import { factCount } from "./register-facts";

/** Register sections without a tab of their own; they share "Reģistrs". */
export const registrySections = (data: Profile) =>
  data.sections.filter(
    (s) =>
      s.id !== quarterSection &&
      s.id !== "eis_contracts" &&
      // UR sanctions-risk rows are part of the sanctions screening tab.
      !(s.id === "sanctions" && data.sanctions_lists) &&
      !(s.id === "eu_projects" && data.funding_count != null),
  );

/** EIS contract documents, open tenders as buyer, offers received, bids, IUB awards or catalogue orders. */
export const hasProcurement = (data: Profile) => {
  const activity = data.procurement_activity;
  return Boolean(
    data.sections.some((s) => s.id === "eis_contracts") ||
    (activity &&
      (activity.open_tenders ||
        activity.bids ||
        activity.offer_lots ||
        activity.awards ||
        activity.catalogue_supplier ||
        activity.catalogue_buyer)),
  );
};

/** The company profile's detail tabs as [key, label], in display order. */
export function companyTopics(data: Profile): [string, string][] {
  const hasTaxes =
    data.taxes.length ||
    data.rating ||
    data.sections.some((s) => s.id === quarterSection && s.rows.length);
  return [
    ["people", "Cilvēki"],
    ["graph", "Saistības"],
    ["chronology", "Hronoloģija"],
    ...(data.financials.length ? [["reports", "Gada pārskati"]] : []),
    ["competitors", "Konkurenti"],
    ...(data.company.address ? [["address", "Adrese"]] : []),
    ...(hasTaxes ? [["tax", "Nodokļi"]] : []),
    ...(hasProcurement(data) ? [["contracts", "Iepirkumi"]] : []),
    ...(data.construction_register ? [["construction", "Būvniecība"]] : []),
    ...(data.funding_count ? [["funding", "Finansējums"]] : []),
    ...(factCount(data.register_facts)
      ? [["records", "Lēmumi un statusi"]]
      : []),
    ...(data.vacancy_count || data.vacancy_history
      ? [["vacancies", "Vakances"]]
      : []),
    ...(data.licence_count ? [["licences", "Licences"]] : []),
    ...(data.ip_rights_count ? [["trademarks", "Preču zīmes"]] : []),
    ...(data.rural_support_count ? [["rural", "Lauku atbalsts"]] : []),
    ...(data.environment_count ? [["environment", "Vide"]] : []),
    ...(data.state_aid_count ? [["state-aid", "Valsts atbalsts"]] : []),
    ...(data.sanctions_lists ? [["sanctions", "Sankcijas"]] : []),
    ...(registrySections(data).length ? [["registry", "Reģistrs"]] : []),
  ] as [string, string][];
}
